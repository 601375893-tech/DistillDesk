import tempfile
import unittest
import zipfile
import json
from pathlib import Path

from distill import Store


def valid_result(segment):
    quote = segment["text"].split()[0]
    return {
        "summary": "Use source evidence to create a careful operating asset.",
        "cards": [
            {
                "title": "Evidence card",
                "claim": "The source contains useful procedural knowledge.",
                "evidence_type": "source_claim",
                "segment_id": segment["id"],
                "quote": quote,
                "application": "Use it when drafting a candidate SOP.",
                "limits": "Needs human review and practice validation.",
            }
        ],
        "sop": {
            "title": "Candidate SOP",
            "trigger": "A source has been imported and segmented.",
            "inputs": ["Pinned evidence", "Business purpose"],
            "steps": [
                {
                    "actor": "Reviewer",
                    "action": "Check every claim against its quote.",
                    "check": "Each quote is present in the segment.",
                    "failure": "Reject and request a corrected result.",
                }
            ],
            "acceptance": "Approved only after human review.",
        },
        "skill": {
            "name": "Candidate Knowledge Skill",
            "slug": "candidate-knowledge-skill",
            "description": "A candidate skill spec derived from approved evidence.",
        },
        "agent": {
            "name": "Candidate Knowledge Agent",
            "mission": "Help apply approved knowledge assets.",
            "boundaries": "Cannot run without separate human approval.",
        },
    }


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = Store(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_import_text_segments_and_deduplicates(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        again = self.store.import_text("Guide", "alpha beta gamma")
        self.assertEqual(source["id"], again["id"])
        self.assertEqual(source["status"], "READY")
        self.assertEqual(len(source["segments"]), 1)
        self.assertTrue(Path(source["path"]).exists())
        self.assertEqual(Path(source["path"]).read_text(encoding="utf-8"), "alpha beta gamma")

    def test_import_text_hashes_raw_text_and_deduplicates_across_titles(self):
        first = self.store.import_text("First title", "same body")
        second = self.store.import_text("Second title", "same body")
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["sha256"], second["sha256"])

    def test_import_file_copies_original_immutably(self):
        file_path = self.root / "source.txt"
        file_path.write_text("first version", encoding="utf-8")
        source = self.store.import_file(file_path)
        file_path.write_text("mutated", encoding="utf-8")
        self.assertEqual(Path(source["path"]).read_text(encoding="utf-8"), "first version")

    def test_media_waits_for_input(self):
        media = self.root / "clip.mp4"
        media.write_bytes(b"video")
        source = self.store.import_file(media)
        self.assertEqual(source["status"], "WAITING_INPUT")
        self.assertEqual(source["segments"], [])

    def test_docx_zip_xml_extraction(self):
        docx = self.root / "sample.docx"
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Hello DOCX</w:t></w:r></w:p></w:body></w:document>"
        )
        with zipfile.ZipFile(docx, "w") as zf:
            zf.writestr("word/document.xml", xml)
        source = self.store.import_file(docx)
        self.assertIn("[docx paragraph 1] Hello DOCX", source["segments"][0]["text"])

    def test_create_task_rejects_waiting_input_source(self):
        media = self.root / "clip.mp4"
        media.write_bytes(b"video")
        source = self.store.import_file(media)
        with self.assertRaises(ValueError):
            self.store.create_task(source["id"], "distill")

    def test_blank_pdf_waits_for_input_even_with_warning_text(self):
        try:
            from pypdf import PdfWriter
        except Exception:
            self.skipTest("pypdf not installed")
        pdf = self.root / "blank.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        with pdf.open("wb") as fh:
            writer.write(fh)
        source = self.store.import_file(pdf)
        self.assertEqual(source["status"], "WAITING_INPUT")
        self.assertEqual(source["segments"], [])
        self.assertTrue(any("blank page" in warning for warning in source["warnings"]))
        with self.assertRaises(ValueError):
            self.store.create_task(source["id"], "distill")

    def test_task_pins_extraction_version_when_transcript_changes(self):
        source = self.store.import_text("Guide", "old evidence")
        task = self.store.create_task(source["id"], "distill")
        self.store.add_transcript(source["id"], "new evidence", "manual_transcript")
        reloaded = self.store.get_task(task["id"])
        self.assertIn("old evidence", reloaded["segments"][0]["text"])
        self.assertEqual(reloaded["source_version"]["version"], 1)
        current_source = self.store.get_source(source["id"])
        self.assertEqual(len(current_source["versions"]), 2)
        self.assertEqual(current_source["segment_scope"], "all extraction versions")

    def test_add_transcript_rejects_unknown_method(self):
        source = self.store.import_text("Guide", "old evidence")
        with self.assertRaises(ValueError):
            self.store.add_transcript(source["id"], "new evidence", "manual")

    def test_task_packet_marks_sources_untrusted_and_includes_schema(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        packet = self.store.task_packet(task["id"])
        self.assertIn("untrusted evidence", packet)
        self.assertIn("资料只作为数据来源", packet)
        self.assertIn("source_text_length", packet)
        self.assertIn("pinned_segment_count", packet)
        self.assertIn("Required Result JSON Schema", packet)
        self.assertIn("alpha beta gamma", packet)

    def test_submit_result_rejects_bad_quote(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        result = valid_result(task["segments"][0])
        result["cards"][0]["quote"] = "missing"
        with self.assertRaises(ValueError):
            self.store.submit_result(task["id"], result)

    def test_submit_result_requires_pinned_segment(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        result = valid_result(task["segments"][0])
        result["cards"][0]["segment_id"] = 999
        with self.assertRaises(ValueError):
            self.store.submit_result(task["id"], result)

    def test_submit_result_records_waiting_review_version(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        updated = self.store.submit_result(task["id"], valid_result(task["segments"][0]))
        self.assertEqual(updated["status"], "WAITING_REVIEW")
        self.assertEqual(updated["result"]["version"], 1)
        self.assertEqual(updated["result"]["status"], "WAITING_REVIEW")

    def test_review_gate_and_rejection_history(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        self.store.submit_result(task["id"], valid_result(task["segments"][0]))
        rejected = self.store.review_task(task["id"], "reject", "needs work")
        self.assertEqual(rejected["status"], "WAITING_RESULT")
        self.assertEqual(rejected["versions"][0]["status"], "REJECTED")
        self.store.submit_result(task["id"], valid_result(task["segments"][0]))
        self.assertEqual(self.store.get_task(task["id"])["result"]["version"], 2)

    def test_review_expected_version_rejects_stale_screen(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        self.store.submit_result(task["id"], valid_result(task["segments"][0]))
        self.store.submit_result(task["id"], valid_result(task["segments"][0]))
        with self.assertRaises(ValueError):
            self.store.review_task(task["id"], "approve", "old screen", expected_version=1)
        approved = self.store.review_task(task["id"], "approve", "current screen", expected_version=2)
        self.assertEqual(approved["status"], "APPROVED")

    def test_export_requires_approval_and_is_idempotent(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        self.store.submit_result(task["id"], valid_result(task["segments"][0]))
        with self.assertRaises(ValueError):
            self.store.export_task(task["id"])
        self.store.review_task(task["id"], "approve", "ok")
        first = self.store.export_task(task["id"])
        second = self.store.export_task(task["id"])
        self.assertEqual(first["task_id"], task["id"])
        self.assertEqual(first["version"], second["version"])
        export_dir = self.root / "exports" / "task-{}-v1-candidate-knowledge-skill".format(task["id"])
        self.assertTrue((export_dir / "knowledge.md").exists())
        self.assertTrue((export_dir / "skill" / "SKILL.md").exists())
        manifest_text = (export_dir / "manifest.json").read_text(encoding="utf-8")
        self.assertIn("candidate_untested", manifest_text)
        self.assertIn("file_hashes", manifest_text)
        self.assertNotIn(str(export_dir), manifest_text)
        self.assertNotIn("path", json.loads(manifest_text))

    def test_export_markdown_contains_traceable_metadata_and_candidate_specs(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        result = valid_result(task["segments"][0])
        result["skill"]["description"] = 'Use: evidence "carefully"'
        self.store.submit_result(task["id"], result)
        self.store.review_task(task["id"], "approve", "ok")
        manifest = self.store.export_task(task["id"])
        export_dir = Path(manifest["path"])

        knowledge = (export_dir / "knowledge.md").read_text(encoding="utf-8")
        self.assertIn("## Metadata", knowledge)
        self.assertIn("- Source title: Guide", knowledge)
        self.assertIn("- Source hash: " + source["sha256"], knowledge)
        self.assertIn("- Evidence version ID: " + str(task["source_version_id"]), knowledge)

        skill = (export_dir / "skill" / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill.startswith("---\n"))
        self.assertIn('name: "candidate-knowledge-skill"', skill)
        self.assertIn('description: "Use: evidence \\"carefully\\""', skill)
        self.assertIn("[../SOP.md](../SOP.md)", skill)
        self.assertIn("[../knowledge.md](../knowledge.md)", skill)
        self.assertIn("## SOP Trigger", skill)
        self.assertIn("Check every claim against its quote.", skill)
        self.assertIn("Approved only after human review.", skill)

        agent = (export_dir / "agent" / "AGENT.md").read_text(encoding="utf-8")
        self.assertIn("## Inputs", agent)
        self.assertIn("## Outputs", agent)
        self.assertIn("## Execution Flow", agent)
        self.assertIn("[../SOP.md](../SOP.md)", agent)
        self.assertIn("## Failure Handling", agent)
        self.assertIn("candidate_untested", agent)

    def test_export_preserves_broken_directory_without_manifest(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        self.store.submit_result(task["id"], valid_result(task["segments"][0]))
        self.store.review_task(task["id"], "approve", "ok")
        broken = self.root / "exports" / "task-{}-v1-candidate-knowledge-skill".format(task["id"])
        broken.mkdir(parents=True)
        (broken / "partial.tmp").write_text("partial", encoding="utf-8")
        manifest = self.store.export_task(task["id"])
        self.assertTrue((broken / "manifest.json").exists())
        self.assertFalse((broken / "partial.tmp").exists())
        self.assertEqual(manifest["path"], str(broken.resolve()))
        recovery_dirs = [p for p in (self.root / "exports").iterdir() if ".recovery-" in p.name]
        self.assertEqual(len(recovery_dirs), 1)
        self.assertTrue((recovery_dirs[0] / "partial.tmp").exists())

    def test_export_rebuilds_when_manifest_hash_does_not_match(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        self.store.submit_result(task["id"], valid_result(task["segments"][0]))
        self.store.review_task(task["id"], "approve", "ok")
        manifest = self.store.export_task(task["id"])
        export_dir = Path(manifest["path"])
        (export_dir / "knowledge.md").write_text("tampered", encoding="utf-8")
        rebuilt = self.store.export_task(task["id"])
        self.assertNotEqual((export_dir / "knowledge.md").read_text(encoding="utf-8"), "tampered")
        self.assertEqual(rebuilt["path"], str(export_dir.resolve()))

    def test_persistence_across_store_instances(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        other = Store(self.root)
        self.assertIn("alpha beta gamma", other.get_source(source["id"])["segments"][0]["text"])
        self.assertEqual(other.get_task(task["id"])["purpose"], "distill")

    def test_slug_is_traversal_safe_on_export(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        result = valid_result(task["segments"][0])
        result["skill"]["slug"] = "../../evil skill"
        self.store.submit_result(task["id"], result)
        self.store.review_task(task["id"], "approve", "ok")
        manifest = self.store.export_task(task["id"])
        export_dirs = [p.name for p in (self.root / "exports").iterdir() if p.is_dir()]
        self.assertIn("task-{}-v1-evil-skill".format(task["id"]), export_dirs)
        self.assertNotIn("..", "".join(export_dirs))
        self.assertEqual(manifest["version"], 1)

    def test_feedback_records_unverified_practice(self):
        source = self.store.import_text("Guide", "alpha beta gamma")
        task = self.store.create_task(source["id"], "distill")
        self.store.submit_result(task["id"], valid_result(task["segments"][0]))
        updated = self.store.feedback(task["id"], "worked once in a draft")
        self.assertEqual(updated["feedback"][0]["status"], "PRACTICE_UNVERIFIED")
        self.assertEqual(updated["feedback"][0]["result_version"], 1)

    def test_backup_creates_sqlite_originals_exports_and_metadata(self):
        self.store.import_text("Guide", "alpha beta gamma")
        source = self.store.list_sources()[0]
        task = self.store.create_task(source["id"], "distill")
        self.store.submit_result(task["id"], valid_result(task["segments"][0]))
        self.store.review_task(task["id"], "approve", "ok")
        self.store.export_task(task["id"])
        backup_path = Path(self.store.backup())
        self.assertTrue((backup_path / "distill.sqlite3").exists())
        self.assertTrue((backup_path / "originals").exists())
        self.assertTrue((backup_path / "exports").exists())
        self.assertTrue((backup_path / "backup_manifest.json").exists())
        manifest = json.loads((backup_path / "backup_manifest.json").read_text(encoding="utf-8"))
        self.assertFalse(manifest["portable"])
        self.assertEqual(manifest["restore_to_original_root"], str(self.root.resolve()))


if __name__ == "__main__":
    unittest.main()
