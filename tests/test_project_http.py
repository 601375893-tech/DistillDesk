"""Project distillation over the real loopback server, using disposable data."""
import base64
import hashlib
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

import test_capabilities
import test_http
from distill import Store, project_export
from test_projects import sample_result


class ProjectHTTPTests(unittest.TestCase):
    setUp = test_http.HTTPTests.setUp
    tearDown = test_http.HTTPTests.tearDown
    request = test_http.HTTPTests.request
    json_request = test_capabilities.EnterpriseHTTPTests.json_request

    def payload(self, mode="plan"):
        source = self.json_request("/api/import/text", {
            "title": "模拟交接记录", "text": "客服核对工单编号，再将待核实的退款原因交给主管。"
        })
        return {
            "title": "售后交接工作台", "purpose": "让客服在交接前定位缺少退款原因的工单。",
            "source_ids": [source["id"]],
            "project": {"mode": mode, "audience": "客服主管", "context": "交接前需要核对工单",
                        "keep": "保留编号", "exclude": "不发送客户消息", "change": "补充交接提示",
                        "environment": "隔离测试库", "acceptance": "缺少原因时显示待复核",
                        "deliverable": "可核查的项目说明",
                        "references": [{"source_id": source["id"], "use": "确认交接顺序"}]},
        }

    def create(self, mode="plan"):
        return self.json_request("/api/tasks", self.payload(mode))

    def submit(self, task):
        return self.json_request("/api/tasks/%d/result" % task["id"], {
            "result": sample_result(task), "expected_version": task["version"], "expected_status": task["status"],
        })

    def test_modes_and_source_roles_survive_reopen_and_are_filterable(self):
        for mode in ("plan", "A", "B", "C"):
            with self.subTest(mode=mode):
                data = self.payload(mode)
                task = self.json_request("/api/tasks", data)
                self.assertEqual(task["project_mode"], mode)
                reopened = Store(self.tmp.name).get_task(task["id"])
                self.assertEqual(reopened["project"], task["project"])
                self.assertEqual(reopened["project"]["references"], data["project"]["references"])
                self.assertEqual(reopened["project"]["keep"], "保留编号")
        rows = self.json_request("/api/task-library")["tasks"]
        self.assertCountEqual([t["project_mode"] for t in rows], ["plan", "A", "B", "C"])

    def test_create_with_only_a_brief_creates_exactly_one_traceable_source_on_retry(self):
        data = {"title": "交接核对", "purpose": "帮助客服发现交接单中缺失的退款原因，输出待复核列表。",
                "project": {"mode": "plan", "audience": "客服", "acceptance": "缺少原因时标为待复核"},
                "source_ids": [], "creation_key": "project-brief-once"}
        first = self.json_request("/api/tasks", data)
        self.assertEqual(self.json_request("/api/tasks", data)["id"], first["id"])
        self.assertEqual(len(self.json_request("/api/sources")), 1)
        self.assertEqual(first["status"], "WAITING_RESULT")
        self.assertIn(data["purpose"], first["segments"][0]["text"])

    def test_saved_project_brief_is_not_runtime_evidence_when_selected_again(self):
        first = self.json_request("/api/tasks", {"title": "原始需求", "purpose": "核对操作入口",
                                                 "project": {"mode": "plan"}})
        self.assertEqual(first["source_version"]["method"], "project_brief")
        reuse = {"title": "对照", "purpose": "梳理调用链", "source_ids": first["source_ids"],
                 "project": {"mode": "A"}, "creation_key": "reuse-brief"}
        task = self.json_request("/api/tasks", reuse)
        self.assertTrue(task["brief_only"])
        self.assertEqual(self.json_request("/api/tasks", reuse)["id"], task["id"])
        result = sample_result(task)
        result["components"][0]["state"] = "已实跑"
        status = self.request("/api/tasks/%d/result" % task["id"], {
            "result": result, "expected_version": 0, "expected_status": "WAITING_RESULT"})[0]
        self.assertEqual(status, 400)
        self.assertEqual(self.submit(task)["status"], "WAITING_REVIEW")

    def test_changed_project_brief_cannot_reuse_creation_key(self):
        data = dict(self.payload(), creation_key="one-project-plan")
        first = self.json_request("/api/tasks", data)
        self.assertEqual(self.json_request("/api/tasks", data)["id"], first["id"])
        for change in ({"mode": "B"}, {"keep": "不保留编号"}):
            with self.subTest(change=change):
                other = dict(data, project=dict(data["project"], **change))
                self.assertEqual(self.request("/api/tasks", other)[0], 400)
        self.assertEqual(len(self.json_request("/api/tasks")), 1)

    def test_enterprise_and_project_are_exclusive_before_any_brief_is_saved(self):
        data = {"title": "交接项目", "purpose": "梳理流程", "source_ids": [],
                "project": {"mode": "plan"}, "capability_category": "R04"}
        self.assertEqual(self.request("/api/tasks", data)[0], 400)
        self.assertEqual(self.json_request("/api/sources"), [])
        self.assertEqual(self.json_request("/api/tasks"), [])

    def test_bad_mode_or_unselected_reference_cannot_be_silently_downgraded(self):
        data = self.payload()
        for invalid in ({"mode": "publish"}, {"mode": "A", "references": [{"source_id": 999, "use": "未选中"}]}):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.request("/api/tasks", dict(data, project=invalid))[0], 400)
        self.assertEqual(self.json_request("/api/tasks"), [])

    def test_same_source_can_still_be_used_by_knowledge_and_enterprise_tasks(self):
        project = self.create()
        data = {"purpose": "提炼方法", "source_id": project["source_id"]}
        for body, marker in ((data, "cards"), (dict(data, capability_category="R04"), "enterprise.v1")):
            with self.subTest(marker=marker):
                task = self.json_request("/api/tasks", body)
                self.assertFalse(task.get("project_mode"))
                status, raw, _ = self.request("/api/tasks/%d/packet" % task["id"])
                self.assertEqual(status, 200)
                self.assertIn(marker, raw.decode())
                self.assertNotIn("project.v1", raw.decode())

    def test_missing_media_holds_one_grouped_project_until_all_evidence_is_available(self):
        data = self.payload("C")
        with patch.object(self.server.extractions, "start"):
            video = self.json_request("/api/import/file", {
                "name": "demo.mp4", "content": base64.b64encode(b"synthetic-video").decode()})
        data["source_ids"].append(video["id"])
        data["project"]["references"].append({"source_id": video["id"], "use": "核对交接画面"})
        task = self.json_request("/api/tasks", data)
        base = "/api/tasks/%d" % task["id"]
        self.assertEqual(task["status"], "WAITING_INPUT")
        self.assertEqual(self.request(base + "/packet")[0], 400)
        self.json_request("/api/sources/%d/transcript" % video["id"],
                          {"text": "核实退款原因后完成交接。", "method": "manual_transcript"})
        ready = self.json_request(base)
        self.assertEqual(ready["status"], "WAITING_RESULT")
        self.assertEqual(ready["project_mode"], "C")
        self.assertEqual(ready["source_ids"], data["source_ids"])
        status, raw, _ = self.request(base + "/packet")
        self.assertEqual(status, 200)
        for marker in ("project.v1", "核对交接画面", "核实退款原因后完成交接。", "客服核对工单编号"):
            self.assertIn(marker, raw.decode())

    def test_project_handoff_reads_current_draft_without_publishing_it(self):
        task = self.create("B")
        base = "/api/tasks/%d" % task["id"]
        token = {"expected_status": task["status"], "expected_version": task["version"]}
        transfer = self.json_request(base + "/handoff", token)
        self.assertEqual(Path(transfer["packet_path"]).read_bytes(), self.request(base + "/packet")[1])
        result_path = Path(transfer["result_path"])
        self.assertIn(Path(self.tmp.name).resolve(), result_path.resolve().parents)
        expected = sample_result(task)
        result_path.write_text(json.dumps(expected, ensure_ascii=False), encoding="utf-8")
        draft = self.json_request(base + "/draft", token)
        self.assertEqual(draft["result"], expected)
        preview = self.json_request(base + "/preview", draft)
        self.assertEqual(preview["summary"], expected["summary"])
        self.assertIsNone(self.json_request(base)["result"])

    def test_handoff_declines_draft_from_another_project_mode(self):
        task = self.create("A")
        base = "/api/tasks/%d" % task["id"]
        token = {"expected_status": task["status"], "expected_version": task["version"]}
        transfer = self.json_request(base + "/handoff", token)
        result_path = Path(transfer["result_path"])
        self.assertIn(Path(self.tmp.name).resolve(), result_path.resolve().parents)
        result_path.write_text(json.dumps(sample_result(self.create("C"))), encoding="utf-8")
        self.assertEqual(self.request(base + "/draft", token)[0], 400)

    def test_foreign_schema_is_rejected_in_both_directions(self):
        project = self.create("A")
        enterprise = self.json_request("/api/tasks", {"source_id": project["source_id"],
                                                     "purpose": "判断升级", "capability_category": "R04"})
        for task, wrong in ((enterprise, sample_result(project)),
                            (project, test_capabilities.judgment_result(enterprise))):
            with self.subTest(task=task["id"]):
                base = "/api/tasks/%d" % task["id"]
                self.assertEqual(self.request(base + "/result", {"result": wrong})[0], 400)
                self.assertIsNone(self.json_request(base)["result"])

    def test_unmatched_quote_does_not_replace_submitted_version(self):
        task = self.submit(self.create())
        base = "/api/tasks/%d" % task["id"]
        result = task["result"]["result"]
        result["evidence"][0]["quote"] = "资料从未提到这句话"
        for route in ("/preview", "/result"):
            self.assertEqual(self.request(base + route, {"result": result})[0], 400)
        self.assertEqual(self.json_request(base)["version"], 1)

    def test_rejection_freezes_v1_and_requires_fresh_review_for_v2(self):
        first = self.submit(self.create("C"))
        base = "/api/tasks/%d" % first["id"]
        note = "请补充失败时的交接恢复说明"
        rejected = self.json_request(base + "/review", {"decision": "reject", "note": note, "expected_version": 1})
        self.assertEqual(rejected["status"], "WAITING_RESULT")
        self.assertIn(note, self.request(base + "/packet")[1].decode())
        second = self.submit(rejected)
        self.assertEqual(second["version"], 2)
        self.assertEqual({v["version"]: v["status"] for v in second["versions"]},
                         {1: "REJECTED", 2: "WAITING_REVIEW"})
        self.assertEqual(self.request(base + "/review", {
            "decision": "approve", "note": "过期审核", "expected_version": 1})[0], 400)

    def test_export_requires_approval_and_downloads_only_project_artifacts(self):
        for mode in ("plan", "A", "B", "C"):
            with self.subTest(mode=mode):
                task = self.submit(self.create(mode))
                base = "/api/tasks/%d" % task["id"]
                self.assertEqual(self.request(base + "/export", {})[0], 400)
                self.assertEqual(self.request(base + "/download?file=project.json")[0], 400)
                self.json_request(base + "/review", {
                    "decision": "approve", "note": "已在隔离样例中核对", "expected_version": 1})
                manifest = self.json_request(base + "/export", {})
                self.assertIn("project.json", manifest["file_hashes"])
                self.assertCountEqual(manifest["file_hashes"], project_export.files(task))
                for file, digest in manifest["file_hashes"].items():
                    status, raw, _ = self.request(base + "/download?file=" + quote(file))
                    self.assertEqual(status, 200, file)
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), digest, file)
                self.assertEqual(self.request(base + "/download?file=capabilities.json")[0], 400)
        self.assertEqual(self.json_request("/api/assets"), [])

    def test_trash_and_restore_retain_the_project_brief_and_pinned_packet(self):
        task = self.create("C")
        base = "/api/tasks/%d" % task["id"]
        before = self.request(base + "/packet")[1]
        self.json_request("/api/task-library", {"action": "trash", "task_ids": [task["id"]]})
        self.assertIn(self.request(base + "/packet")[0], (400, 404))
        self.json_request("/api/task-library", {"action": "restore", "task_ids": [task["id"]]})
        self.assertEqual(self.json_request(base)["project"], task["project"])
        self.assertEqual(self.request(base + "/packet")[1], before)

    def test_permanent_deletion_removes_only_project_and_preserves_original_source(self):
        task = self.create("B")
        self.json_request("/api/task-library", {"action": "trash", "task_ids": [task["id"]]})
        self.json_request("/api/task-library", {
            "action": "purge", "task_ids": [task["id"]], "confirm": "永久删除"})
        self.assertEqual(self.json_request("/api/task-library")["tasks"], [])
        self.assertIn(self.request("/api/tasks/%d" % task["id"])[0], (400, 404))
        self.assertEqual(self.json_request("/api/sources/%d" % task["source_id"])["id"], task["source_id"])
        with self.server.store._transaction() as db:
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())


if __name__ == "__main__":
    unittest.main()
