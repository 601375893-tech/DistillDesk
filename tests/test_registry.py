"""Asset indexing and human trial records on isolated, real task versions."""

import copy
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from distill import Store, registry
from test_capabilities import judgment_result


class RegistryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(folder.name)
        with self.store._transaction() as conn:
            registry.init_db(conn)
        source = self.store.import_text("售后工单", "同一问题已交接仍未处理")
        self.task = self.store.create_task(source["id"], "判断是否转交", capability_category="R04")
        self.task_id = self.task["id"]
        self.result = judgment_result(self.task)
        second = copy.deepcopy(self.result["capability_assets"][0])
        second["title"] = "转交前复核"
        self.result["capability_assets"].append(second)
        self.body = {
            "expected_version": 1, "asset_index": 0, "creation_key": "trial-one",
            "case_description": "工单 A 的转接条件复核", "observed_result": "主管确认需要转接",
            "reviewer": "值班主管", "evidence_ref": "测试工单 A 第三次跟进", "verdict": "pass",
        }

    def record(self, **changes):
        with self.store._transaction() as conn:
            task = self.store._get_task(conn, self.task_id)
            return registry.record_trial(conn, task, dict(self.body, **changes))

    def assets(self):
        with self.store._transaction() as conn:
            return registry.list_assets(conn)

    def approve(self):
        self.store.submit_result(self.task_id, self.result)
        self.store.review_task(self.task_id, "approve", "测试审核", expected_version=1)

    def test_latest_result_only_and_no_source_text(self):
        self.assertEqual(self.assets(), [])
        self.store.submit_result(self.task_id, self.result)
        self.result["capability_assets"].pop()
        self.result["capability_assets"][0]["title"] = "新标题"
        self.store.submit_result(self.task_id, self.result)
        asset, = self.assets()
        self.assertEqual(asset["title"], "新标题")
        self.assertEqual(asset["asset_id"], "T{}-V2-A1".format(self.task_id))
        self.assertEqual(asset["status"], "WAITING_REVIEW")
        self.assertEqual(asset["evidence_count"], 1)
        self.assertNotIn(self.task["segments"][0]["text"], json.dumps(asset, ensure_ascii=False))

    def test_unreviewed_stale_invalid_and_unsupported_inputs(self):
        with self.assertRaises(ValueError):
            self.record()
        self.store.submit_result(self.task_id, self.result)
        with self.assertRaises(ValueError):
            self.record()
        self.store.review_task(self.task_id, "approve", "测试审核", expected_version=1)
        for changes in [
            {"expected_version": 2}, {"expected_version": True},
            {"asset_index": -1}, {"asset_index": 2}, {"asset_index": False},
            {"case_description": " "}, {"reviewer": None}, {"evidence_ref": ""},
            {"observed_result": []}, {"creation_key": ""}, {"verdict": "approved"},
            {"maturity": "M3"},
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.record(**changes)
        self.assertEqual([a["trial_count"] for a in self.assets()], [0, 0])

    def test_retry_is_atomic_and_cannot_reassign_to_another_asset(self):
        self.approve()
        with ThreadPoolExecutor(max_workers=3) as pool:
            first, *others = pool.map(lambda _: self.record(), range(3))
        self.assertEqual([first, first], others)
        self.assertNotIn("creation_key", first)
        with self.assertRaises(ValueError):
            self.record(asset_index=1)
        with self.assertRaises(ValueError):
            self.record(observed_result="冲突内容")
        with self.store._transaction() as conn:
            self.assertEqual(registry.trials(conn, self.task_id), [first])
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM events WHERE step = 'record_trial'"
            ).fetchone()[0], 1)

    def test_failed_and_followup_trials_are_visible_after_reopening_without_promoting(self):
        self.approve()
        self.store.export_task(self.task_id)
        before = self.store.get_task(self.task_id)
        failure = self.record(verdict="fail", observed_result="误转交")
        retest = self.record(creation_key="retest", verdict="inconclusive", observed_result="待主管复查")
        self.record(creation_key="other", asset_index=1)
        self.store = Store(self.store.root)
        with self.store._transaction() as conn:
            history = registry.trials(conn, self.task_id)
            self.assertEqual(history[1:], [retest, failure])
            self.assertEqual(registry.trials(conn, self.task_id + 1), [])
        first, second = self.assets()
        self.assertEqual((first["trial_count"], first["last_verdict"]), (2, "inconclusive"))
        self.assertEqual((second["trial_count"], second["last_verdict"]), (1, "pass"))
        after = self.store.get_task(self.task_id)
        self.assertEqual(after["status"], before["status"])
        self.assertEqual(after["result"], before["result"])
        self.assertEqual(after["reviews"], before["reviews"])
