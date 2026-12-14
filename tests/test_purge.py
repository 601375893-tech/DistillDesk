"""Filesystem and evidence boundaries for permanent deletion in disposable stores."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from distill import Store
from distill.jobs import ExtractionJobs
from test_core import valid_result


class PurgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "library")

    def trash(self, *ids):
        self.store.manage_library(dict(action="trash", source_ids=list(ids)))

    def purge(self, *ids):
        return self.store.manage_library(dict(action="purge", source_ids=list(ids), confirm="永久删除"))

    def media(self):
        clip = self.root / "clip.mp4"
        clip.write_bytes(b"simulated media")
        return self.store.import_file(clip)

    def test_physical_removal_scoped_to_owned_files_and_finished_jobs(self):
        media = self.media()
        sid, copy = media["id"], Path(media["path"])
        neighbor = copy.parent / "keep.txt"
        neighbor.write_text("another file")
        def extract(path, out):
            (out / "transcript.txt").write_text("private")
            return {"method": "asr_transcript", "text": "unreferenced evidence"}
        jobs = ExtractionJobs(self.store, extract)
        job = jobs.start(sid)
        jobs.pending.join()
        folder = self.store.root / "extractions" / job["id"]
        self.assertTrue(folder.is_dir())
        backup = Path(self.store.backup())
        self.trash(sid)
        self.assertTrue(copy.exists())
        self.assertFalse(self.purge(sid, sid)["cleanup_pending"])
        self.assertFalse(copy.exists())
        self.assertFalse(folder.exists())
        self.assertEqual(neighbor.read_text(), "another file")
        self.assertEqual((self.root / "clip.mp4").read_bytes(), b"simulated media")
        self.assertTrue((backup / copy.relative_to(self.store.root)).is_file())
        with self.assertRaises(ValueError):
            jobs.latest(sid)
        with self.store._transaction() as conn:
            for table in ("sources", "segments", "extraction_versions", "extraction_jobs",
                          "events", "library_items", "pending_file_cleanup"):
                self.assertEqual(conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0, table)

    def test_pins_keep_their_checksum_and_only_locked_versions_after_restart(self):
        source = self.store.import_text("删除前标题", "locked evidence")
        sid = source["id"]
        task = self.store.create_task(sid, "提取流程", title="自定义任务标题")
        self.store.add_transcript(sid, "unused version", "manual_transcript")
        self.trash(sid)
        self.purge(sid)
        reopened = Store(self.store.root)
        self.assertEqual(reopened.list_sources(), [])
        self.assertEqual(reopened.library_snapshot()["sources"], [])
        locked = reopened.get_task(task["id"])
        self.assertEqual(locked["title"], task["title"])
        self.assertEqual(locked["source"]["sha256"], source["sha256"])
        self.assertEqual(locked["source"]["path"], "")
        self.assertEqual(len(locked["source"]["versions"]), 1)
        packet = reopened.task_packet(task["id"])
        self.assertNotIn("删除前标题", packet)
        self.assertIn("locked evidence", packet)
        self.assertNotIn("unused version", packet)
        reopened.submit_result(task["id"], valid_result(locked["segments"][0]))
        reopened.review_task(task["id"], "approve", "测试", expected_version=1)
        self.assertTrue(Path(reopened.export_task(task["id"])["path"]).is_dir())
        with reopened._transaction() as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("SELECT count(*) FROM segments").fetchone()[0], 1)

    def test_reject_external_path_or_symlink_and_roll_back_whole_batch(self):
        a = self.store.import_text("笔记", "safe")
        b = self.media()
        external = self.root / "clip.mp4"
        self.trash(a["id"], b["id"])
        with self.store._transaction() as conn:
            conn.execute("UPDATE sources SET path=? WHERE id=?", (str(external), b["id"]))
        with self.assertRaises(ValueError):
            self.purge(a["id"], b["id"])
        with self.store._transaction() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM pending_file_cleanup").fetchone()[0], 0)
            conn.execute("UPDATE sources SET path=? WHERE id=?", (b["path"], b["id"]))
        copy = Path(b["path"])
        copy.unlink()
        copy.symlink_to(external)
        with self.assertRaises(ValueError):
            self.purge(a["id"], b["id"])
        self.assertTrue(Path(a["path"]).exists())
        self.assertTrue(external.is_file())
        self.assertEqual(len(self.store.library_snapshot()["sources"]), 2)

    def test_unpinned_group_and_in_progress_extraction_are_protected(self):
        media = self.media()
        sid = media["id"]
        task = self.store.create_task(source_ids=[sid], purpose="待补充")
        self.trash(sid)
        with self.assertRaisesRegex(ValueError, "等待证据"):
            self.purge(sid)
        self.store.manage_library(dict(action="restore", source_ids=[sid]))
        self.store.add_transcript(sid, "new text", "manual_transcript")
        self.assertEqual(self.store.get_task(task["id"])["status"], "WAITING_RESULT")
        ExtractionJobs(self.store, lambda p, out: {})
        self.trash(sid)
        with self.store._transaction() as conn:
            conn.execute("INSERT INTO extraction_jobs VALUES(?,?,'RUNNING',NULL,NULL,'now','now')", ("a"*32, sid))
        with self.assertRaisesRegex(ValueError, "识别中"):
            self.purge(sid)
        self.assertTrue(Path(media["path"]).exists())

    def test_finished_folder_pins_before_deletion_without_visiting_task_page(self):
        sid = self.media()["id"]
        task = self.store.create_task(source_ids=[sid], purpose="归档")
        self.assertEqual(task["status"], "WAITING_INPUT")
        self.store.add_transcript(sid, "late evidence", "manual_transcript")
        self.trash(sid)
        self.purge(sid)
        self.assertIn("late evidence", self.store.task_packet(task["id"]))

    def test_failed_file_cleanup_retries_on_startup_without_deleting_a_reimport(self):
        a = self.store.import_text("A", "one")
        b = self.store.import_text("B", "two")
        self.trash(a["id"], b["id"])
        with patch.object(Path, "unlink", side_effect=PermissionError):
            self.assertTrue(self.purge(a["id"], b["id"])["cleanup_pending"])
        self.assertEqual(self.store.library_snapshot()["sources"], [])
        new = self.store.import_text("B", "two")
        self.assertNotEqual(new["id"], b["id"])
        reopened = Store(self.store.root)
        self.assertFalse(Path(a["path"]).exists())
        self.assertEqual(Path(new["path"]).read_text(), "two")
        self.assertEqual([s["id"] for s in reopened.list_sources()], [new["id"]])

    def test_cleanup_queue_can_repeat_after_same_path_reimport(self):
        first = self.store.import_text("Guide", "same source")
        self.trash(first["id"])
        with patch.object(Path, "unlink", side_effect=PermissionError):
            self.assertTrue(self.purge(first["id"])["cleanup_pending"])
        second = self.store.import_text("Guide", "same source")
        self.trash(second["id"])
        self.assertFalse(self.purge(second["id"])["cleanup_pending"])
        self.assertFalse(Path(second["path"]).exists())

    def test_cleanup_preserves_reimport_under_case_alias_and_replaced_file(self):
        a = self.store.import_text("Guide", "same source")
        b = self.store.import_text("Independent", "other content")
        self.trash(a["id"], b["id"])
        with patch.object(Path, "unlink", side_effect=PermissionError):
            self.assertTrue(self.purge(a["id"], b["id"])["cleanup_pending"])
        old = Path(a["path"])
        alias = old.with_name("guide.txt")
        if not alias.exists():
            os.link(old, alias)
        self.store.import_text("guide", "same source")
        replacement = self.root / "new.txt"
        replacement.write_text("not the old file")
        replacement.replace(b["path"])
        Store(self.store.root)
        self.assertTrue(old.samefile(alias))
        self.assertEqual(Path(b["path"]).read_text(), "not the old file")
