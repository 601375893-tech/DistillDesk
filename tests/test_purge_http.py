"""Permanent deletion contracts, exercised only in disposable loopback stores."""
import unittest

import test_library_http


class PurgeHTTPTests(unittest.TestCase):
    setUp = test_library_http.LibraryHTTPTests.setUp
    tearDown = test_library_http.LibraryHTTPTests.tearDown
    request = test_library_http.LibraryHTTPTests.request
    json_request = test_library_http.LibraryHTTPTests.json_request
    manage = test_library_http.LibraryHTTPTests.manage
    source = test_library_http.LibraryHTTPTests.source

    def purge(self, ids):
        self.manage("purge", source_ids=ids, confirm="永久删除")

    def assert_rejected_without_changes(self, ids, **fields):
        before = self.json_request("/api/library")
        status, _, _ = self.request("/api/library", dict(fields, action="purge", source_ids=ids))
        self.assertEqual(status, 400)
        self.assertEqual(self.json_request("/api/library"), before)

    def test_only_trashed_sources_may_be_purged(self):
        self.assert_rejected_without_changes([self.source()["id"]], confirm="永久删除")

    def test_missing_or_incorrect_confirmation_preserves_trash(self):
        ids = [self.source()["id"]]
        self.manage("trash", source_ids=ids)
        for fields in ({}, {"confirm": True}, {"confirm": "删除"}):
            with self.subTest(fields=fields):
                self.assert_rejected_without_changes(ids, **fields)

    def test_mixed_selection_does_not_purge_the_first_valid_member(self):
        ids = [self.source(title)["id"] for title in ("待删除", "仍在使用")]
        self.manage("trash", source_ids=ids[:1])
        self.assert_rejected_without_changes(ids, confirm="永久删除")
        self.manage("restore", source_ids=ids[:1])

    def test_batch_purge_removes_only_selected_records_from_all_library_views(self):
        ids = [self.source(title)["id"] for title in ("甲", "乙", "保留")]
        self.manage("create_collection", name="同批资料", source_ids=ids)
        self.manage("trash", source_ids=ids[:2])
        self.purge(ids[:2])
        snapshot = self.json_request("/api/library")
        self.assertEqual([s["id"] for s in snapshot["sources"]], ids[2:])
        self.assertEqual([s["id"] for s in self.json_request("/api/sources")], ids[2:])
        self.assertEqual(snapshot["collections"][0]["source_ids"], ids[2:])
        for sid in ids[:2]:
            self.assertIn(self.request(f"/api/sources/{sid}")[0], (400, 404))

    def test_restore_cannot_bring_back_a_purged_source(self):
        ids = [self.source()["id"]]
        self.manage("trash", source_ids=ids)
        self.purge(ids)
        status, _, _ = self.request("/api/library", {"action": "restore", "source_ids": ids})
        self.assertEqual(status, 400)
        self.assertEqual(self.json_request("/api/library")["sources"], [])

    def test_reimport_after_purge_creates_a_fresh_record_even_with_history(self):
        for linked in (False, True):
            with self.subTest(linked=linked):
                title = "已有历史" if linked else "普通资料"
                sid = self.source(title)["id"]
                if linked:
                    self.json_request("/api/tasks", {"source_id": sid, "purpose": "保留历史"})
                self.manage("trash", source_ids=[sid])
                self.purge([sid])
                new = self.source(title)
                self.assertNotEqual(new["id"], sid)
                self.assertFalse(new.get("restored_from_trash"))
                self.assertIn(self.request(f"/api/sources/{sid}")[0], (400, 404))

    def test_locked_group_evidence_remains_accessible_after_both_sources_are_purged(self):
        ids = [self.source(title)["id"] for title in ("主资料", "补充资料")]
        task = self.json_request("/api/tasks", {"source_ids": ids, "purpose": "联合复核"})
        self.manage("trash", source_ids=ids)
        self.purge(ids)
        self.assertEqual(self.json_request("/api/library")["sources"], [])
        self.assertEqual(self.json_request("/api/sources"), [])
        history = self.json_request("/api/tasks/%s" % task["id"])
        self.assertEqual({s["source_id"] for s in task["segments"]}, set(ids))
        self.assertEqual(len(history["segments"]), len(task["segments"]))
        for old, current in zip(task["segments"], history["segments"]):
            self.assertNotIn(old["source_title"], current["source_title"])
            self.assertEqual(current, dict(old, source_title=current["source_title"]))

    def test_default_task_title_and_source_labels_no_longer_show_purged_name(self):
        name = "应隐去的独立文件名"
        source = self.json_request("/api/import/text", {"title": name, "text": "保留已锁定的引文。"})
        sid = source["id"]
        task = self.json_request("/api/tasks", {"source_id": sid, "purpose": "核对引文"})
        self.assertEqual(task["title"], name)
        self.manage("trash", source_ids=[sid])
        self.purge([sid])
        self.assertNotIn(name, str(self.json_request("/api/library")))
        summary, = self.json_request("/api/task-summaries")
        self.assertNotIn(name, summary["title"])
        history = self.json_request("/api/tasks/%s" % task["id"])
        self.assertNotIn(name, history["title"])
        self.assertNotIn(name, history["source"]["title"])
        self.assertNotIn(name, history["sources"][0]["title"])

    def test_history_does_not_make_purged_source_available_for_a_new_task(self):
        sid = self.source()["id"]
        self.json_request("/api/tasks", {"source_id": sid, "purpose": "已有任务"})
        self.manage("trash", source_ids=[sid])
        self.purge([sid])
        status, _, _ = self.request("/api/tasks", {"source_id": sid, "purpose": "新任务"})
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
