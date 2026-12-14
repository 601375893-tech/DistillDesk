"""Workspace HTTP contracts on a private server and temporary database."""
import json
import unittest
from pathlib import Path

import test_capabilities
import test_http
from test_core import valid_result


class WorkspaceHTTPTests(unittest.TestCase):
    setUp = test_http.HTTPTests.setUp
    tearDown = test_http.HTTPTests.tearDown
    request = test_http.HTTPTests.request
    json_request = test_capabilities.EnterpriseHTTPTests.json_request
    group_request = test_capabilities.EnterpriseHTTPTests.group_request

    def enterprise(self):
        task = self.json_request("/api/tasks", self.group_request())
        return "/api/tasks/%d" % task["id"], test_capabilities.judgment_result(task)

    def test_summary_counts_distinct_sources_without_copying_result_or_evidence(self):
        base, result = self.enterprise()
        task = self.json_request(base + "/result", {"result": result, "expected_version": 0})
        row, = self.json_request("/api/task-summaries")
        self.assertEqual(row["source_count"], 2)
        for key in ("id", "version", "title", "capability_category", "status", "purpose"):
            self.assertEqual(row[key], task[key])
        self.assertFalse({"segments", "source_ids", "sources", "result", "versions", "events"} & row.keys())
        self.assertNotIn(task["segments"][0]["text"], json.dumps(row, ensure_ascii=False))

    def test_preview_reports_locked_source_coverage_without_changing_task(self):
        base, result = self.enterprise()
        before = self.json_request(base)
        preview = self.json_request(base + "/preview", {"result": result})
        self.assertEqual(preview["version"], 0)
        self.assertEqual(preview["quality"]["cited_source_count"], 2)
        self.assertEqual(preview["card_count"], len(result["cards"]))
        self.assertEqual(self.json_request(base), before)
        self.assertEqual(self.json_request("/api/assets"), [])

    def test_rejection_invalidates_old_draft_and_refreshes_revision_instructions(self):
        base, result = self.enterprise()
        self.json_request(base + "/result", {"result": result})
        page = {"expected_version": 1, "expected_status": "WAITING_REVIEW"}
        old = self.json_request(base + "/handoff", page)
        Path(old["result_path"]).write_text(json.dumps(result))
        note = "请复查重复投诉的转交例外"
        self.json_request(base + "/review", {"decision": "reject", "note": note, "expected_version": 1})
        for action in ("handoff", "draft", "result"):
            self.assertEqual(self.request(base + "/" + action, dict(page, result=result))[0], 400)
        page["expected_status"] = "WAITING_RESULT"
        new = self.json_request(base + "/handoff", page)
        self.assertNotEqual(new["packet_path"], old["packet_path"])
        self.assertIn(note, Path(new["packet_path"]).read_text())
        self.assertEqual(self.request(base + "/draft", page)[0], 400)
        revised = self.json_request(base + "/result", dict(page, result=result))
        self.assertEqual(revised["version"], 2)

    def test_preview_rejects_quote_from_newer_extraction(self):
        base, result = self.enterprise()
        asset = result["capability_assets"][0]
        source_id = asset["evidence"][0]["source_id"]
        replacement = "新增材料，仅限新版"
        self.server.store.add_transcript(source_id, replacement, "manual_transcript")
        for refs in (asset["evidence"], asset["payload"]["EVIDENCE"]):
            refs[0]["quote"] = replacement
        self.assertEqual(self.request(base + "/preview", {"result": result})[0], 400)
        self.assertEqual(self.json_request(base)["version"], 0)

    def test_stale_tab_cannot_overwrite_result_or_use_previous_handoff(self):
        base, result = self.enterprise()
        body = {"expected_version": 0, "result": result}
        self.json_request(base + "/result", body)
        for action in ("result", "handoff", "draft"):
            with self.subTest(action=action):
                status, raw, _ = self.request(base + "/" + action, body)
                self.assertEqual(status, 400)
                self.assertIn("版本", json.loads(raw)["error"])
        self.assertEqual(self.json_request(base)["version"], 1)

    def test_local_draft_roundtrip_uses_downloadable_packet_and_requires_manual_submission(self):
        base, result = self.enterprise()
        version = {"expected_version": 0}
        prepared = self.json_request(base + "/handoff", version)
        packet = Path(prepared["packet_path"])
        self.assertIn(Path(self.tmp.name).resolve(), packet.resolve().parents)
        self.assertEqual(packet.read_bytes(), self.request(base + "/packet")[1])
        self.assertEqual(self.request(base + "/draft", version)[0], 400)
        Path(prepared["result_path"]).write_text(json.dumps(result), encoding="utf-8")
        draft = self.json_request(base + "/draft", version)
        self.assertEqual(draft["result"], result)
        self.assertEqual(self.json_request(base)["status"], "WAITING_RESULT")

    def test_trial_requires_approval_and_indexes_retries_once_without_promoting(self):
        base, result = self.enterprise()
        self.json_request(base + "/result", {"expected_version": 0, "result": result})
        body = {
            "expected_version": 1, "asset_index": 0, "creation_key": "case-retry",
            "case_description": "测试转交", "observed_result": "误转交",
            "reviewer": "测试主管", "evidence_ref": "测试记录 A", "verdict": "fail",
        }
        self.assertEqual(self.request(base + "/trial", body)[0], 400)
        self.json_request(base + "/review", {"decision": "approve", "note": "测试审核", "expected_version": 1})
        trial = self.json_request(base + "/trial", body)
        self.assertEqual(self.json_request(base + "/trial", body), trial)
        row, = self.json_request("/api/assets")
        self.assertEqual(row["asset_id"], trial["asset_id"])
        self.assertEqual((row["trial_count"], row["last_verdict"]), (1, "fail"))
        task = self.json_request(base)
        self.assertEqual(task["trials"], [trial])
        self.assertEqual(task["status"], "APPROVED")

    def test_general_task_preserves_unversioned_submission_and_stays_out_of_asset_library(self):
        source = self.server.store.import_text("通用记录", "原有流程仍可使用")
        task = self.json_request("/api/tasks", {"source_id": source["id"], "purpose": "通用蒸馏"})
        base = "/api/tasks/%d" % task["id"]
        body = {"result": valid_result(task["segments"][0])}
        self.assertIsNone(self.json_request(base + "/preview", body)["quality"])
        self.assertEqual(self.request(base + "/handoff", {"expected_version": 0})[0], 400)
        self.assertEqual(self.json_request(base + "/result", body)["status"], "WAITING_REVIEW")
        self.assertEqual(self.json_request("/api/task-summaries")[0]["source_count"], 1)
        self.assertEqual(self.json_request("/api/assets"), [])


if __name__ == "__main__":
    unittest.main()
