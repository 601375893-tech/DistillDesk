"""Task organisation and irreversible deletion against isolated SQLite stores."""
import tempfile
import unittest
from pathlib import Path

from distill import Store
from test_capabilities import judgment_result
from test_core import valid_result


class TaskLibraryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(folder.name)
        self.source = self.store.import_text("原始材料", "同一问题已交接仍未处理")
        self.sid = self.source["id"]
        self.a = self.store.create_task(self.sid, "普通任务")["id"]
        self.b = self.store.create_task(self.sid, "企业判断", capability_category="R04")["id"]

    def manage(self, action, **params):
        return self.store.manage_task_library(dict(params, action=action))

    def rows(self):
        return {t["id"]: t for t in self.store.task_library_snapshot()["tasks"]}

    def purge(self, *ids):
        self.manage("purge", task_ids=list(ids), confirm="永久删除")

    def test_task_categories_and_collections_are_independent_from_sources(self):
        self.store.manage_library(dict(action="create_and_categorize", name="售后", source_ids=[self.sid]))
        self.store.manage_library(dict(action="create_collection", name="流程", source_ids=[self.sid]))
        before = self.store.library_snapshot()
        cat = self.manage("create_and_categorize", name="售后", task_ids=[self.a, self.b])["id"]
        group = self.manage("create_collection", name="流程", task_ids=[self.a])["id"]
        self.manage("rename_category", category_id=cat, name="客户服务")
        self.manage("rename_collection", collection_id=group, name="案例")
        self.assertEqual(self.store.library_snapshot(), before)
        self.assertEqual(self.rows()[self.b]["capability_category"], "R04")

    def test_category_removal_clears_members_including_recycled_tasks(self):
        cat = self.manage("create_category", name="课程")["id"]
        self.manage("categorize", category_id=cat, task_ids=[self.a, self.b])
        self.assertEqual(self.rows()[self.a]["category_id"], cat)
        self.manage("trash", task_ids=[self.b])
        self.manage("delete_category", category_id=cat)
        self.manage("restore", task_ids=[self.b])
        self.assertTrue(all(t["category_id"] is None for t in self.rows().values()))

    def test_membership_changes_only_affect_target_collection(self):
        first = self.manage("create_collection", name="第一批", task_ids=[self.a])["id"]
        second = self.manage("create_collection", name="第二批", task_ids=[self.a, self.b])["id"]
        self.manage("add_to_collection", collection_id=first, task_ids=[self.b, self.b])
        self.assertCountEqual(self.rows()[self.b]["collection_ids"], [first, second])
        self.manage("remove_from_collection", collection_id=first, task_ids=[self.b])
        self.assertEqual(self.rows()[self.b]["collection_ids"], [second])
        self.manage("delete_collection", collection_id=second)
        self.assertEqual(self.rows()[self.a]["collection_ids"], [first])
        self.assertEqual(self.rows()[self.b]["collection_ids"], [])

    def test_restart_and_restore_preserve_metadata_and_pinned_evidence(self):
        cat = self.manage("create_and_categorize", name="课程", task_ids=[self.a])["id"]
        group = self.manage("create_collection", name="入门", task_ids=[self.a, self.b])["id"]
        packet = self.store.task_packet(self.a)
        self.manage("trash", task_ids=[self.a])
        self.store.add_transcript(self.sid, "后续更正", "manual_transcript")
        self.store = Store(self.store.root)
        self.assertTrue(self.rows()[self.a]["trashed_at"])
        self.manage("restore", task_ids=[self.a])
        task = self.rows()[self.a]
        self.assertIsNone(task["trashed_at"])
        self.assertEqual(task["category_id"], cat)
        self.assertEqual(task["collection_ids"], [group])
        self.assertEqual(self.store.task_packet(self.a), packet)

    def test_latest_review_status_tracks_rejected_and_resubmitted_versions(self):
        result = valid_result(self.source["segments"][0])
        self.store.submit_result(self.a, result)
        self.store.review_task(self.a, "reject", "补充材料", expected_version=1)
        row = self.rows()[self.a]
        self.assertEqual(row["status"], "WAITING_RESULT")
        self.assertEqual(row["latest_version_status"], "REJECTED")
        self.store.submit_result(self.a, result)
        row = self.rows()[self.a]
        self.assertEqual((row["version"], row["latest_version_status"]), (2, "WAITING_REVIEW"))

    def test_invalid_or_mixed_batch_causes_no_partial_write(self):
        self.manage("trash", task_ids=[self.b])
        before = self.store.task_library_snapshot()
        for body in (
            dict(action="trash", task_ids=[self.a, 9999]),
            dict(action="restore", task_ids=[self.b, self.a]),
            dict(action="create_and_categorize", task_ids=[self.a, self.b], name="错误"),
            dict(action="trash", task_ids=[True]),
            dict(action="trash", task_ids=[self.a], force=True),
            dict(action="trash", source_ids=[self.sid]),
            dict(action="purge", task_ids=[self.b, self.a], confirm="永久删除"),
        ):
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    self.store.manage_task_library(body)
                self.assertEqual(self.store.task_library_snapshot(), before)

    def test_permanent_deletion_requires_trashed_state_and_precise_confirmation(self):
        with self.assertRaises(ValueError):
            self.purge(self.a)
        self.manage("trash", task_ids=[self.a])
        for extra in ({}, {"confirm": True}, {"confirm": "删除"}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.manage("purge", task_ids=[self.a], **extra)
        self.manage("restore", task_ids=[self.a])
        self.assertEqual(self.store.get_task(self.a)["purpose"], "普通任务")

    def test_bulk_permanent_deletion_leaves_trashed_source_recoverable(self):
        self.store.manage_library(dict(action="trash", source_ids=[self.sid]))
        self.manage("trash", task_ids=[self.a, self.b, self.a])
        self.purge(self.a, self.b, self.b)
        self.assertEqual(self.rows(), {})
        self.assertTrue(self.store.get_source(self.sid)["trashed_at"])
        self.store.manage_library(dict(action="restore", source_ids=[self.sid]))
        self.assertEqual(self.store.get_source(self.sid)["segments"], self.source["segments"])

    def test_only_unreferenced_historical_versions_are_released_on_partial_purge(self):
        self.store.add_transcript(self.sid, "后续更正", "manual_transcript")
        newest = self.store.create_task(self.sid, "复核更正")
        self.store.manage_library(dict(action="trash", source_ids=[self.sid]))
        self.store.manage_library(dict(action="purge", source_ids=[self.sid], confirm="永久删除"))
        self.manage("trash", task_ids=[self.a, self.b])
        self.purge(self.a, self.b)
        retained = self.store.get_task(newest["id"])
        self.assertEqual(retained["source_version_id"], newest["source_version_id"])
        self.assertEqual(retained["segments"][0]["text"], "后续更正")
        self.assertEqual(len(retained["source"]["versions"]), 1)

    def test_purge_leaves_other_tasks_and_the_original_file_intact(self):
        self.manage("create_collection", name="共同合集", task_ids=[self.a, self.b])
        old_packet = self.store.task_packet(self.b)
        original = Path(self.source["path"])
        original_bytes = original.read_bytes()
        self.manage("trash", task_ids=[self.a])
        self.purge(self.a)
        self.store = Store(self.store.root)
        self.assertEqual(list(self.rows()), [self.b])
        self.assertEqual(self.store.task_library_snapshot()["collections"][0]["task_ids"], [self.b])
        self.assertEqual(self.store.task_packet(self.b), old_packet)
        self.assertEqual(self.store.get_source(self.sid), self.source)
        self.assertEqual(original.read_bytes(), original_bytes)
        self.assertEqual(self.store.library_snapshot()["sources"][0]["task_ids"], [self.b])

    def test_purge_does_not_erase_previously_exported_files(self):
        self.store.submit_result(self.a, valid_result(self.source["segments"][0]))
        self.store.review_task(self.a, "approve", "测试审核", expected_version=1)
        folder = Path(self.store.export_task(self.a)["path"])
        files = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
        self.assertTrue(files)
        self.manage("trash", task_ids=[self.a])
        self.purge(self.a)
        for path, content in files.items():
            self.assertEqual(path.read_bytes(), content)

    def test_enterprise_trials_survive_restore_and_are_removed_with_the_task(self):
        self.store.submit_result(self.b, judgment_result(self.store.get_task(self.b)))
        self.store.review_task(self.b, "approve", "模拟审核", expected_version=1)
        self.store.record_trial(self.b, {
            "expected_version": 1, "asset_index": 0, "creation_key": "trial",
            "case_description": "模拟案例", "observed_result": "主管复核",
            "reviewer": "测试人员", "evidence_ref": "合成凭据", "verdict": "pass",
        })
        self.store.feedback(self.b, "后续复核")
        before = self.store.get_task(self.b)
        self.manage("trash", task_ids=[self.b])
        self.manage("restore", task_ids=[self.b])
        self.assertEqual(self.store.get_task(self.b), before)
        self.manage("trash", task_ids=[self.b])
        self.purge(self.b)
        self.assertEqual(self.store.list_assets(), [])
        with self.store._transaction() as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            for table in ("capability_trials", "task_versions", "task_sources", "reviews", "feedback", "events"):
                self.assertIsNone(conn.execute(f"SELECT 1 FROM {table} WHERE task_id=?", (self.b,)).fetchone(), table)

    def test_historical_evidence_is_only_released_when_no_remaining_task_needs_it(self):
        self.store.manage_library(dict(action="trash", source_ids=[self.sid]))
        self.store.manage_library(dict(action="purge", source_ids=[self.sid], confirm="永久删除"))
        self.manage("trash", task_ids=[self.a, self.b])
        self.purge(self.a)
        self.manage("restore", task_ids=[self.b])
        self.assertIn(self.source["segments"][0]["text"], self.store.task_packet(self.b))
        self.manage("trash", task_ids=[self.b])
        self.purge(self.b)
        with self.store._transaction() as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            for table in ("sources", "segments", "extraction_versions", "pinned_source_hashes"):
                self.assertIsNone(conn.execute(f"SELECT 1 FROM {table}").fetchone(), table)


if __name__ == "__main__":
    unittest.main()
