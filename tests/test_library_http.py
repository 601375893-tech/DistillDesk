"""Library management over the loopback API, with per-test temporary stores."""
import json
import unittest
from pathlib import Path

import test_capabilities
import test_http


class LibraryHTTPTests(unittest.TestCase):
    setUp = test_http.HTTPTests.setUp
    tearDown = test_http.HTTPTests.tearDown
    request = test_http.HTTPTests.request
    json_request = test_capabilities.EnterpriseHTTPTests.json_request
    upload_session = test_http.HTTPTests.upload_session

    def manage(self, action, **fields):
        return self.json_request("/api/library", dict(fields, action=action))

    def source(self, title="售后记录"):
        return self.json_request("/api/import/text", {"title": title, "text": title + "，交接前确认凭据。"})

    def test_library_write_without_csrf_is_rejected(self):
        self.token = ""
        status, _, _ = self.request("/api/library", {"action": "create_category", "name": "课程"})
        self.assertEqual(status, 403)
        self.assertEqual(self.json_request("/api/library")["categories"], [])

    def test_library_includes_membership_and_usage_for_each_source(self):
        ids = [self.source(name)["id"] for name in ("记录一", "记录二")]
        category = self.manage("create_category", name="资料整理")["id"]
        self.manage("categorize", category_id=category, source_ids=ids)
        group = self.manage("create_collection", name="联合判断", source_ids=ids)["id"]
        task = self.json_request("/api/tasks", {"source_ids": ids, "purpose": "联合分析"})
        snapshot = self.json_request("/api/library")
        self.assertEqual([c["id"] for c in snapshot["categories"]], [category])
        self.assertCountEqual(snapshot["collections"][0]["source_ids"], ids)
        self.assertCountEqual([row["id"] for row in snapshot["sources"]], ids)
        self.assertEqual(snapshot["tasks"], [{"id": task["id"], "title": task["title"]}])
        for row in snapshot["sources"]:
            self.assertEqual(row["task_ids"], [task["id"]])
            self.assertEqual(row["collection_ids"], [group])
            self.assertEqual(row["category_id"], category)
            self.assertEqual(row["media_type"], "text")
            self.assertEqual(row["task_count"], 1)
            self.assertIsNone(row["trashed_at"])

    def test_trash_hides_only_from_active_list_and_restore_reuses_the_id(self):
        source = self.source()
        self.manage("trash", source_ids=[source["id"]])
        self.assertEqual(self.json_request("/api/sources"), [])
        item, = self.json_request("/api/library")["sources"]
        self.assertTrue(item["trashed_at"])
        detail = self.json_request("/api/sources/%s" % source["id"])
        self.assertEqual(detail["trashed_at"], item["trashed_at"])
        self.manage("restore", source_ids=[source["id"]])
        active, = self.json_request("/api/sources")
        self.assertEqual(active["id"], source["id"])

    def test_trashing_secondary_source_preserves_task_packet_and_locked_evidence(self):
        ids = [self.source(name)["id"] for name in ("售后记录", "转交规范")]
        task = self.json_request("/api/tasks", {
            "source_ids": ids, "purpose": "复核案例", "capability_category": "R04",
        })
        base = "/api/tasks/%s" % task["id"]
        result = test_capabilities.judgment_result(task)
        packet = self.request(base + "/packet")[1]
        self.manage("trash", source_ids=ids[1:])
        self.assertEqual(self.request(base + "/packet")[1], packet)
        self.assertEqual(self.json_request(base)["segments"], task["segments"])
        preview = self.json_request(base + "/preview", {"result": result})
        self.assertEqual(preview["quality"]["cited_source_count"], 2)

    def test_new_single_and_grouped_tasks_reject_trashed_sources(self):
        first, second = self.source("待分析")["id"], self.source("移除")["id"]
        self.manage("trash", source_ids=[second])
        for fields in ({"source_id": second}, {"source_ids": [first, second]}):
            with self.subTest(fields=fields):
                status, _, _ = self.request("/api/tasks", dict(fields, purpose="不应建任务"))
                self.assertEqual(status, 400)
        self.assertEqual(self.json_request("/api/task-summaries"), [])

    def test_trashed_media_cannot_start_an_extraction(self):
        fixture = Path(self.tmp.name) / "sample.mp4"
        fixture.write_bytes(b"synthetic media")
        sid = self.server.store.import_file(fixture)["id"]
        self.server.extractions.extractor = lambda *_: {"method": "ocr", "text": "测试"}
        self.manage("trash", source_ids=[sid])
        status, _, _ = self.request("/api/sources/%s/extract" % sid, {"force": True})
        self.assertEqual(status, 400)
        self.assertIsNone(self.json_request("/api/sources/%s/extraction" % sid))

    def test_reimport_restores_both_pasted_text_and_chunked_files_without_new_evidence(self):
        for create in (self.source, lambda: self.upload_session("课程.txt", [b"evidence notes"])):
            source = create()
            self.manage("trash", source_ids=[source["id"]])
            restored = create()
            self.assertTrue(restored["restored_from_trash"])
            self.assertEqual(restored["id"], source["id"])
            self.assertEqual(restored["segments"], source["segments"])
        self.assertEqual(len(self.json_request("/api/sources")), 2)

    def test_invalid_member_aborts_the_entire_trash_request(self):
        sid = self.source()["id"]
        before = self.json_request("/api/library")
        status, raw, _ = self.request("/api/library", {"action": "trash", "source_ids": [sid, sid + 1]})
        self.assertEqual(status, 400)
        self.assertTrue(json.loads(raw)["error"])
        self.assertEqual(self.json_request("/api/library"), before)


if __name__ == "__main__":
    unittest.main()
