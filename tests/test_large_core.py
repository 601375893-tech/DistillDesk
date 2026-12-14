import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from distill.core import Store

class LargeFileTests(unittest.TestCase):
    def test_media_import_streams_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "large.mp4"
            block = b"large-media-stream" * 65536
            digest = hashlib.sha256()
            with source.open("wb") as stream:
                for _ in range(50):
                    stream.write(block)
                    digest.update(block)
            store = Store(root / "store")
            with patch.object(Path, "read_bytes", side_effect=AssertionError("whole-file read")):
                first = store.import_file(source)
                second = store.import_file(source)
            self.assertEqual(first["sha256"], digest.hexdigest())
            self.assertEqual(first["id"], second["id"])
            self.assertEqual(Path(first["path"]).stat().st_size, source.stat().st_size)
            self.assertEqual(first["status"], "WAITING_INPUT")

    def test_large_documents_are_preserved_for_manual_evidence(self):
        import zipfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            store = Store(root / "store")
            for name, budget in (("x.txt", "TEXT_BYTES"), ("x.docx", "DOCX_XML_BYTES"),
                                 ("x.pdf", "PDF_BYTES"), ("x.md", "MAX_EXTRACTED_CHARS")):
                path = root / name
                if path.suffix == ".docx":
                    with zipfile.ZipFile(path, "w") as z:
                        z.writestr("word/document.xml", "<document/>")
                else:
                    path.write_text("example " + name, encoding="utf-8")
                with patch("distill.core." + budget, 4):
                    source = store.import_file(path)
                self.assertEqual(source["status"], "WAITING_INPUT")
                self.assertEqual(Path(source["path"]).read_bytes(), path.read_bytes())
                self.assertFalse(source["segments"])
                self.assertEqual(store.add_transcript(source["id"], "reviewed", "ocr")["status"], "READY")
