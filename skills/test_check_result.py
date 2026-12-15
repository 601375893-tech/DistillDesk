"""Run from the repository root with python3 -B skills/test_check_result.py."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skills.check_result import OfflinePreview, decode  # noqa: E402
from distill import Store, capabilities, projects

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from test_core import valid_result  # noqa: E402
from test_packet_depth import filled_result  # noqa: E402
from test_projects import sample_result  # noqa: E402


class DetachedPackets(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(folder.name)
        self.ids = [self.store.import_text(name, text)["id"] for name, text in (
            ("客服", "收到重复工单。\n```\n相关记录另存。"),
            ("交接", "先排查重复工单再转交。"),
        )]

    def check(self, task, result):
        preview = OfflinePreview(self.store.task_packet(task["id"]))
        expected = self.store.preview_result(task["id"], result)
        for key in ("summary", "quality", "card_count", "evidence_count"):
            self.assertEqual(preview.check(result)[key], expected[key])
        return preview

    def test_knowledge(self):
        task = self.store.create_task(source_ids=self.ids, purpose="排查")
        result = valid_result(task["segments"][0])
        preview = self.check(task, result)
        result["cards"][0]["quote"] = "凭空捏造"
        with self.assertRaisesRegex(ValueError, "exact segment substring"):
            preview.check(result)
        with self.assertRaises(ValueError):
            OfflinePreview(self.store.task_packet(task["id"]).replace("收到", "已收到"))
        with self.assertRaises(ValueError):
            decode('{"title":1,"title":2}')

    def test_enterprise(self):
        for row in capabilities.catalog()["categories"]:
            with self.subTest(category=row["id"]):
                task = self.store.create_task(source_ids=self.ids, purpose="交接", capability_category=row["id"])
                result = filled_result(task)
                preview = self.check(task, result)
                result["capability_assets"][0]["evidence"][0]["extraction_version_id"] += 1
                with self.assertRaises(ValueError):
                    preview.check(result)

    def test_projects(self):
        for mode in projects.MODE_LABELS:
            with self.subTest(mode=mode):
                task = self.store.create_task(source_ids=self.ids, purpose="对照", title="工单", project={"mode": mode})
                result = sample_result(task)
                preview = self.check(task, result)
                result["evidence"].pop()
                with self.assertRaisesRegex(ValueError, "覆盖"):
                    preview.check(result)


if __name__ == "__main__":
    unittest.main()
