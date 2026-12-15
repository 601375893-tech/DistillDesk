"""Portable desktop startup invariants. No GUI or real user directories."""
import contextlib
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desktop.desktop_entry import prepare_demo
from distill import Store


class DesktopDemo(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve() / "测试 工作区"
        self.root.mkdir()
        self.demo = self.root / "demo"

    def prepare(self):
        with contextlib.redirect_stdout(io.StringIO()):
            prepare_demo(self.demo)

    def test_interruption_then_reopen_retains_paths_and_personal_data(self):
        def interrupted(stage):
            stage.mkdir()
            (stage / "partial").touch()
            raise OSError("interrupted")
        with patch("scripts.demo.build", interrupted), self.assertRaises(OSError):
            self.prepare()
        self.assertFalse(self.demo.exists())
        self.prepare()
        store = Store(self.demo)
        self.assertEqual(len(store.list_sources()), 4)
        with contextlib.closing(sqlite3.connect(store.db_path)) as conn:
            for (path,) in conn.execute("SELECT path FROM sources"):
                self.assertTrue(Path(path).is_relative_to(self.demo))
                self.assertTrue(Path(path).is_file())
            for (path,) in conn.execute("SELECT error FROM events WHERE step='export_task'"):
                self.assertTrue((Path(path) / "SOP.md").is_file())
        store.import_text("new", "existing changes")
        self.prepare()
        self.assertEqual(len(store.list_sources()), 5)
        self.assertTrue((Path(store.export_task(1)["path"]) / "SOP.md").is_file())
        self.assertFalse((self.root / "data").exists())

    def test_unrecognized_directory_is_preserved(self):
        self.demo.mkdir()
        (self.demo / "original").touch()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertEqual([p.name for p in self.demo.iterdir()], ["original"])
