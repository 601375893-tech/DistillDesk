"""Run the public demo without installed packages, sockets or model workers."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from distill import Store

ROOT = Path(__file__).resolve().parents[1]
OFFLINE = """
import runpy, sys
def offline(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'subprocess.Popen'):
        raise AssertionError(event)
sys.addaudithook(offline)
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name='__main__')
"""


class DemoTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name) / "sample repo"
        self.root.mkdir()
        for folder in ("distill", "examples", "scripts"):
            shutil.copytree(ROOT / folder, self.root / folder, ignore=shutil.ignore_patterns("__pycache__"))

    def demo(self, *args, success=True):
        p = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", "-c", OFFLINE,
                            "scripts/demo.py", *args], cwd=self.root, encoding="utf-8",
                           capture_output=True, timeout=30)
        self.assertEqual(p.returncode, 0 if success else 2, p.stderr)
        return p.stdout if success else p.stderr

    def test_offline_walkthrough_and_export_integrity(self):
        self.assertIn("Rejected a fabricated quote", self.demo())
        self.assertFalse((self.root / "data").exists())
        data = self.root / ".demo"
        store = Store(data)
        self.assertEqual(len(store.list_sources()), 4)
        self.assertEqual(len(store.list_tasks()), 2)
        task = store.get_task(1)
        self.assertEqual(task["status"], "EXPORTED")
        self.assertEqual(task["version"], 1)
        self.assertEqual(len(task["source_ids"]), 3)
        packet = (data / "knowledge.md").read_text(encoding="utf-8")
        for card in task["result"]["result"]["cards"]:
            self.assertIn(card["quote"], packet)
        export = data / "exports/task-1-v1-export-triage"
        manifest = json.loads((export / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "candidate_untested")
        self.assertEqual(set(manifest["file_hashes"]),
                         {"knowledge.md", "SOP.md", "skill/SKILL.md", "agent/AGENT.md"})
        for path, digest in manifest["file_hashes"].items():
            self.assertEqual(hashlib.sha256((export / path).read_bytes()).hexdigest(), digest)
        project = store.get_task(2)
        self.assertEqual(project["status"], "WAITING_REVIEW")
        self.assertEqual(project["project_mode"], "plan")
        self.assertTrue((data / "project.md").is_file())
        with self.assertRaises(ValueError):
            store.export_task(2)

    def test_repeat_preserves_edits_without_touching_database(self):
        self.demo("--data", "custom folder")
        self.assertFalse((self.root / ".demo").exists())
        data = self.root / "custom folder"
        (data / "knowledge.md").write_text("User edits", encoding="utf-8")
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in data.rglob("*") if p.is_file()}
        self.assertIn("Kept all files", self.demo("--data", "custom folder"))
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns)
                                  for p in data.rglob("*") if p.is_file()})

    def test_never_opens_an_existing_non_demo_folder(self):
        data = self.root / ".demo"
        data.mkdir()
        db = data / "distill.sqlite3"
        db.write_bytes(b"user data")
        self.assertIn("Destination exists", self.demo(success=False))
        self.assertEqual(list(data.iterdir()), [db])
        self.assertEqual(db.read_bytes(), b"user data")
