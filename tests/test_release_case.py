"""The public release case works in a blank workspace without Git or the ZIP."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from community.field import catalog_entry, instantiate
from community.field.verify import COMMIT, SHA256, verify
from distill import Store


class ReleaseCaseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store = Store(temporary.name)

    def test_offline_import_pins_each_source_and_requires_review(self):
        entry = catalog_entry()
        self.assertTrue(all(isinstance(v, str) for v in entry.values()))
        self.assertIn(COMMIT, entry["source_text"])
        self.assertIn(SHA256, entry["source_text"])
        self.store.import_text("Other", "A pre-existing document moves segment IDs.")
        with patch("subprocess.check_output", side_effect=AssertionError):
            task = instantiate(self.store, entry["id"])
        self.assertEqual((task["status"], task["version"]), ("WAITING_REVIEW", 1))
        sources = {s["id"]: s for s in task["segments"]}
        cards = task["result"]["result"]["cards"]
        self.assertEqual(len(cards), 4)
        self.assertEqual(len({sources[c["segment_id"]]["source_id"] for c in cards}), 4)
        for card in cards:
            self.assertIn(card["quote"], sources[card["segment_id"]]["text"])
        with self.assertRaises(ValueError):
            self.store.export_task(task["id"])
        self.store.review_task(task["id"], "approve", "Isolated test only", expected_version=1)
        manifest = self.store.export_task(task["id"])
        self.assertIn("复核清单", (Path(manifest["path"]) / "SOP.md").read_text(encoding="utf-8"))
        self.assertEqual(instantiate(self.store)["status"], "EXPORTED")

    def test_retry_respects_rejection_and_trash(self):
        task = instantiate(self.store)
        self.store.review_task(task["id"], "reject", "Missing CI logs", expected_version=1)
        retry = instantiate(self.store)
        self.assertEqual((retry["id"], retry["version"], retry["status"]),
                         (task["id"], 1, "WAITING_RESULT"))
        self.store.manage_task_library(dict(action="trash", task_ids=[task["id"]]))
        with self.assertRaisesRegex(ValueError, "回收站"):
            instantiate(self.store)
        self.assertEqual(len(self.store.task_library_snapshot()["tasks"]), 1)
        self.assertEqual(len(self.store.list_sources()), 4)

    def test_wrong_download_stops_before_git_or_unpacking(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "wrong.zip"
            archive.write_bytes(b"wrong file")
            with self.assertRaisesRegex(ValueError, "摘要不匹配"):
                verify(archive)
