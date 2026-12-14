import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from collections import namedtuple
from distill.uploads import UploadManager

class UploadStorageTests(unittest.TestCase):
    def test_disk_preflight_accounts_for_original_copy(self):
        with tempfile.TemporaryDirectory() as d:
            uploads = UploadManager(d)
            usage = namedtuple("usage", "total used free")(200000000, 0, 64*1024*1024+150)
            with patch("distill.uploads.shutil.disk_usage", return_value=usage):
                with self.assertRaisesRegex(ValueError, "磁盘空间不足"):
                    uploads.create("source.mp4", 100)
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_expired_session_cleanup_preserves_recent_upload(self):
        with tempfile.TemporaryDirectory() as d:
            uploads = UploadManager(d)
            old = uploads.create("old.mp4", 100)
            recent = uploads.create("new.mp4", 100)
            old_meta = Path(d)/old["id"]/"meta.json"
            os.utime(old_meta, (time.time()-90000, time.time()-90000))
            uploads.cleanup_expired()
            self.assertFalse(old_meta.parent.exists())
            self.assertTrue((Path(d)/recent["id"]).exists())

    def test_startup_only_removes_matching_expired_sessions(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            manager = UploadManager(root)
            (root / "unrelated").mkdir()
            (root / "unrelated" / "notes").write_text("keep")
            (root / "loose-file").write_text("keep")
            keep = []
            for damage in ("missing", "corrupt", "wrong-id", "wrong-size", "wrong-state",
                           "bad-name", "extra-file", "extra-payload", "invalid-id", "missing-format", "wrong-offset"):
                directory = root / manager.create("sample.txt", 1)["id"]
                if damage == "invalid-id":
                    directory = directory.rename(root / "not-a-session")
                path = directory / "meta.json"
                meta = json.loads(path.read_text())
                if damage == "missing":
                    path.unlink()
                elif damage == "corrupt":
                    path.write_text("{")
                elif damage == "missing-format":
                    meta.pop("format")
                    path.write_text(json.dumps(meta))
                elif damage.startswith("extra-"):
                    other = directory if damage == "extra-file" else directory / "payload"
                    (other / "notes").write_text("keep")
                else:
                    meta.update({"wrong-id": {"id": "Z" * 32}, "wrong-size": {"size": False},
                                 "wrong-offset": {"offset": 1}, "wrong-state": {"state": "unknown"}, "bad-name": {"name": "../notes"},
                                 "invalid-id": {"id": directory.name}}[damage])
                    path.write_text(json.dumps(meta))
                if path.exists():
                    os.utime(path, (1, 1))
                keep.append(directory)
            before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
            UploadManager(root)
            self.assertEqual(before, {p: p.read_bytes() for p in root.rglob("*") if p.is_file()})
            for directory in keep:
                with self.assertRaises(ValueError):
                    manager.cancel(directory.name)
                self.assertTrue(directory.is_dir())

    def test_cleanup_rejects_links_at_every_session_level(self):
        for part in ("", "meta.json", "payload", "payload/upload.bin"):
            with self.subTest(part=part), tempfile.TemporaryDirectory() as d:
                root = Path(d) / "uploads"
                manager = UploadManager(root)
                directory = root / manager.create("test.txt", 1)["id"]
                os.utime(directory / "meta.json", (1, 1))
                linked = directory / part
                target = linked.rename(Path(d) / "target")
                linked.symlink_to(target, target_is_directory=target.is_dir())
                UploadManager(root)
                self.assertTrue(linked.is_symlink())
                self.assertTrue(target.exists())
                with self.assertRaises(ValueError):
                    manager.append_chunk(directory.name, 0, "YQ==")
                self.assertEqual((directory / "payload" / "upload.bin").read_bytes(), b"")

    def test_expired_interrupted_import_is_cleaned_up(self):
        with tempfile.TemporaryDirectory() as d:
            manager = UploadManager(d)
            sid = manager.create("done.txt", 1)["id"]
            manager.append_chunk(sid, 0, "YQ==")
            manager.complete(sid)
            os.utime(Path(d) / sid / "meta.json", (1, 1))
            UploadManager(d)
            self.assertFalse((Path(d) / sid).exists())

    def test_other_files_are_not_replaced_or_deleted_on_completion(self):
        with tempfile.TemporaryDirectory() as d:
            manager = UploadManager(d)
            sid = manager.create("notes.txt", 1)["id"]
            manager.append_chunk(sid, 0, "YQ==")
            notes = Path(d) / sid / "payload" / "notes.txt"
            notes.write_text("keep")
            with self.assertRaises(ValueError):
                manager.complete(sid)
            with self.assertRaises(ValueError):
                manager.finish_cleanup(sid)
            self.assertEqual(notes.read_text(), "keep")

    def test_linked_root_is_not_used(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "target"
            target.mkdir()
            root = Path(d) / "uploads"
            root.symlink_to(target, target_is_directory=True)
            with self.assertRaises(ValueError):
                UploadManager(root)
