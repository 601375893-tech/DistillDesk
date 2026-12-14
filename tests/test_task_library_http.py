"""API contracts for organising tasks, served on per-test loopback ports."""
import unittest

import test_capabilities
import test_http


class TaskLibraryHTTPTests(unittest.TestCase):
    setUp = test_http.HTTPTests.setUp
    tearDown = test_http.HTTPTests.tearDown
    request = test_http.HTTPTests.request
    json_request = test_capabilities.EnterpriseHTTPTests.json_request
    group_request = test_capabilities.EnterpriseHTTPTests.group_request

    def manage(self, action, **params):
        return self.json_request("/api/task-library", dict(params, action=action))

    def test_writes_require_csrf(self):
        status, _, _ = self.request("/api/task-library", {"action": "create_category", "name": "课程"},
                                    headers={"X-CSRF-Token": ""})
        self.assertEqual(status, 403)
        self.assertEqual(self.json_request("/api/task-library")["categories"], [])

    def test_snapshot_includes_task_organisation_and_filter_fields_without_evidence_body(self):
        task = self.json_request("/api/tasks", self.group_request())
        tid = task["id"]
        category = self.manage("create_and_categorize", name="客服", task_ids=[tid])
        group = self.manage("create_collection", name="转交", task_ids=[tid])
        snap = self.json_request("/api/task-library")
        item, = snap["tasks"]
        for field in ("id", "title", "purpose", "status", "version", "capability_category",
                      "created_at", "updated_at"):
            self.assertEqual(item[field], task[field], field)
        self.assertEqual(item["source_count"], 2)
        self.assertIsNone(item["trashed_at"])
        self.assertEqual(item["category_id"], category["id"])
        self.assertEqual(item["collection_ids"], [group["id"]])
        self.assertEqual(snap["collections"][0]["task_ids"], [tid])
        self.assertNotIn(task["segments"][0]["text"], str(snap))

    def test_recycling_hides_task_and_assets_until_restored(self):
        task = self.json_request("/api/tasks", self.group_request())
        tid = task["id"]
        self.server.store.submit_result(tid, test_capabilities.judgment_result(task))
        routes = ["/api/tasks", "/api/task-summaries", "/api/assets"]
        before = {r: self.json_request(r) for r in routes}
        self.assertTrue(all(before.values()))
        self.manage("trash", task_ids=[tid])
        self.assertTrue(self.json_request("/api/task-library")["tasks"][0]["trashed_at"])
        for route in routes:
            self.assertEqual(self.json_request(route), [], route)
        self.manage("restore", task_ids=[tid])
        for route in routes:
            self.assertEqual(self.json_request(route), before[route], route)

    def test_recycled_task_cannot_be_read_or_updated_from_stale_detail_page(self):
        task = self.json_request("/api/tasks", self.group_request())
        tid = task["id"]
        url = f"/api/tasks/{tid}"
        self.manage("trash", task_ids=[tid])
        for suffix, body in (("", None), ("/packet", None), ("/feedback", {"text": "过期页面的反馈"}),
                             ("/result", {"result": test_capabilities.judgment_result(task)})):
            with self.subTest(suffix=suffix):
                self.assertIn(self.request(url + suffix, body)[0], (400, 404, 409))
        self.manage("restore", task_ids=[tid])
        self.assertEqual(self.json_request(url)["version"], 0)
        self.assertEqual(self.json_request(url)["feedback"], [])

    def test_purged_task_disappears_from_both_libraries_and_cannot_be_restored(self):
        task = self.json_request("/api/tasks", self.group_request())
        tid = task["id"]
        self.manage("trash", task_ids=[tid])
        self.manage("purge", task_ids=[tid], confirm="永久删除")
        self.assertEqual(self.json_request("/api/task-library")["tasks"], [])
        self.assertEqual(self.json_request("/api/library")["tasks"], [])
        self.assertIn(self.request(f"/api/tasks/{tid}")[0], (400, 404))
        self.assertEqual(self.request("/api/task-library", {"action": "restore", "task_ids": [tid]})[0], 400)


if __name__ == "__main__":
    unittest.main()
