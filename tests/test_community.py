"""The same kits must work in a populated, offline workspace with arbitrary IDs."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from community.kits import bind_evidence, catalog, instantiate
from distill import Store


class CommunityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "existing")

    def test_catalog_to_review_to_export(self):
        self.store.import_text("Existing", "Unrelated source")
        kits = catalog()
        self.assertEqual(len(kits), 10)
        self.assertEqual({k["kind"] for k in kits}, {"knowledge", "enterprise", "project"})
        for kit in kits:
            with self.subTest(kit=kit["id"]):
                self.assertTrue(all(isinstance(value, str) for value in kit.values()))
                for name in ("title", "industry", "summary", "purpose", "template", "review", "source_text"):
                    self.assertTrue(kit[name].strip())
                self.assertIn("虚构", kit["source_text"])
                task = instantiate(self.store, kit["id"])
                self.assertEqual((task["version"], task["status"]), (1, "WAITING_REVIEW"))
                self.assertEqual(task["source"]["title"], "虚构原文 · " + kit["title"])
                self.assertEqual(task["capability_category"] or "", kit["category"])
                self.assertEqual(task["project_mode"] or "", kit["mode"])
                result = task["result"]["result"]
                if kit["kind"] == "enterprise":
                    self.assertEqual(task["quality"]["cited_source_count"], 1)
                if kit["kind"] == "project":
                    if kit["mode"] == "A":
                        self.assertNotIn("tests", result)
                    else:
                        self.assertTrue(result["tests"])
                        self.assertTrue(all(t["status"] == "未执行" for t in result["tests"]))
                segments = {s["id"]: s["text"] for s in task["segments"]}
                for ref in result.get("cards", result.get("evidence")):
                    self.assertIn(ref["quote"], segments[ref["segment_id"]])
                with self.assertRaises(ValueError):
                    self.store.export_task(task["id"])
                self.store.review_task(task["id"], "approve", "Isolated test", expected_version=1)
                pack = self.store.export_task(task["id"])
                expected = {"knowledge": "SOP.md", "enterprise": "capabilities.json", "project": "project.json"}
                self.assertTrue((Path(pack["path"]) / expected[kit["kind"]]).is_file())
                self.assertEqual(instantiate(self.store, kit["id"])["status"], "EXPORTED")
        self.assertEqual(len(self.store.list_tasks()), len(kits))
        self.assertEqual(len(self.store.list_sources()), len(kits) + 1)

    def test_catalog_skill_and_target_alignment(self):
        from collections import Counter
        from community.resources import NAMES, BASE, ROOT
        kits = catalog()
        self.assertEqual(Counter(kit["track"] for kit in kits), dict(general=10))
        self.assertEqual({k["direction"] for k in kits if k["kind"] == "knowledge"},
                         {"notes", "sop", "skill", "agent"})
        self.assertEqual({k["mode"] for k in kits if k["kind"] == "project"}, {"A", "B", "C", "plan"})
        self.assertEqual({k["skill"] for k in kits}, set(NAMES) - set(BASE))
        for k in kits:
            with self.subTest(task=k["id"]):
                name = k["skill"]
                self.assertEqual(name, "distilldesk-" + k["id"])
                self.assertIn("$" + name, k["try_prompt"])
                self.assertTrue(k["input"] and k["output"] and k["materials"])
                folder = ROOT / "skills" / name
                self.assertIn("name: " + name, (folder / "SKILL.md").read_text())
                self.assertIn("$" + name, (folder / "agents/openai.yaml").read_text())
        self.assertEqual(len(set(NAMES) - set(BASE)), 10)

    def test_removed_examples_do_not_create_or_modify_tasks(self):
        source = self.store.import_text("Existing", "Independent record")
        existing = self.store.create_task(source["id"], "Existing", creation_key="community:apparel-size")
        for key in ("selection-rule", "return-insight", "traffic-test", "creative-brief",
                    "apparel-size", "content-opening", "training-handover", "pickup-exception",
                    "edit-conflict", "studio-waitlist"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "未知案例"):
                instantiate(self.store, key)
        self.assertEqual(self.store.get_task(existing["id"])["title"], "Existing")
        self.assertEqual(len(self.store.list_sources()), 1)
        self.assertEqual(len(self.store.list_tasks()), 1)

    def test_parallel_clicks_do_not_duplicate_or_overwrite_review(self):
        key = "book-action"
        with ThreadPoolExecutor(max_workers=4) as pool:
            tasks = list(pool.map(lambda _: instantiate(self.store, key), range(6)))
        self.assertEqual({(task["id"], task["version"]) for task in tasks}, {(1, 1)})
        self.assertEqual(len(self.store.list_sources()), 1)
        self.store.review_task(1, "reject", "Check measurements again", expected_version=1)
        reopened = instantiate(Store(self.store.root), key)
        self.assertEqual((reopened["version"], reopened["status"]), (1, "WAITING_RESULT"))
        self.store.manage_task_library({"action": "trash", "task_ids": [1]})
        with self.assertRaisesRegex(ValueError, "回收站"):
            instantiate(self.store, key)
        self.assertFalse(self.store.list_tasks())

    def test_creation_key_collision_preserves_unrelated_task(self):
        source = self.store.import_text("Other", "Unrelated source")
        task = self.store.create_task(source["id"], "Unrelated", creation_key="community:book-action")
        with self.assertRaisesRegex(ValueError, "其他来源"):
            instantiate(self.store, "book-action")
        self.assertEqual(self.store.get_task(task["id"])["version"], 0)
        self.assertEqual(len(self.store.list_sources()), 1)

    def test_interrupted_submission_resumes_without_duplicates(self):
        with patch.object(self.store, "submit_result", side_effect=OSError):
            with self.assertRaises(OSError):
                instantiate(self.store, "decision-log")
        task = instantiate(self.store, "decision-log")
        self.assertEqual(task["status"], "WAITING_REVIEW")
        self.assertEqual(len(self.store.list_tasks()), 1)
        self.assertEqual(len(self.store.list_sources()), 1)

    def test_existing_trash_and_user_edits_are_preserved(self):
        kit = catalog()[0]
        source = self.store.import_text("Previously imported", kit["source_text"])
        self.store.manage_library({"action": "trash", "source_ids": [source["id"]]})
        with self.assertRaisesRegex(ValueError, "回收站"):
            instantiate(self.store, kit["id"])
        self.assertFalse(self.store.list_sources())
        self.store.manage_library({"action": "restore", "source_ids": [source["id"]]})
        self.store.add_transcript(source["id"], "Revised source", "manual_transcript")
        with self.assertRaisesRegex(ValueError, "不同的文字版本"):
            instantiate(self.store, kit["id"])
        self.assertFalse(self.store.list_tasks())

    def test_untrusted_id_ambiguous_and_missing_quotes(self):
        for bad in [None, [], "../../README", "kits.py"]:
            with self.assertRaises(ValueError):
                instantiate(self.store, bad)
        self.assertFalse(self.store.list_sources())
        task = {"segments": [{"text": "A B"}, {"text": "A C"}]}
        for quote in ("A", "not in either segment"):
            with self.assertRaisesRegex(ValueError, "唯一定位"):
                bind_evidence(task, {"cards": [{"quote": quote}]})

    def test_cli_can_build_offline_and_refuses_an_existing_directory(self):
        target = self.root / "new collection"
        cmd = [sys.executable, "-B", "-S", "-m", "community.kits", "--data", str(target)]
        cwd = Path(__file__).resolve().parents[1]
        subprocess.run(cmd, cwd=cwd, capture_output=True, check=True)
        self.assertEqual(len(Store(target).list_tasks()), len(catalog()))
        refused = subprocess.run(cmd, cwd=cwd, capture_output=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(len(Store(target).list_tasks()), len(catalog()))
