"""Imported links belong to the captured source and only newly created tasks."""
import tempfile
import unittest
from pathlib import Path

from distill import Store


class LinkOriginTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "library")
        self.first = dict(url="https://example.com/first", kind="article", method="web_article",
                          fetched_at="2026-12-01T08:00:00Z", sha256="a" * 64)
        self.other = dict(self.first, url="https://example.org/other", sha256="b" * 64)

    def test_legacy_source_stays_pinned_and_reimport_does_not_mutate_prior_packet(self):
        sid = self.store.import_text("已有资料", "相同正文")["id"]
        original = self.store.create_task(sid, "旧任务")
        packet = self.store.task_packet(original["id"])
        first = self.store.import_text("新名称", "相同正文", origin=self.first)
        self.assertEqual(first["title"], "已有资料")
        self.assertEqual(first["links"], [self.first])
        task = self.store.create_task(sid, "首次收录")
        before = self.store.task_packet(task["id"])
        self.assertIn(self.first["url"], before)
        self.store.import_text("重收录", "相同正文", origin=dict(self.first, fetched_at="later"))
        self.store.manage_library(dict(action="trash", source_ids=[sid]))
        restored = self.store.import_text("第二来源", "相同正文", origin=self.other)
        self.assertTrue(restored["restored_from_trash"])
        self.assertEqual(len(restored["versions"]), 1)
        reopened = Store(self.store.root)
        self.assertEqual(reopened.task_packet(original["id"]), packet)
        self.assertEqual(reopened.task_packet(task["id"]), before)
        self.assertNotIn("links", reopened.get_task(original["id"])["source"])
        self.assertEqual(reopened.get_task(task["id"])["source"]["links"], [self.first])
        self.assertEqual(len(reopened.list_sources()), 1)
        latest = reopened.create_task(sid, "所有来源")
        for item in [restored, reopened.get_source(sid), reopened.list_sources()[0],
                     reopened.library_snapshot()["sources"][0], latest["source"]]:
            self.assertEqual(item["links"], [self.first, self.other])

    def test_grouped_media_waits_for_evidence_but_links_are_pinned_at_creation(self):
        path = self.root / "random.mp4"
        path.write_bytes(b"fixture")
        link = dict(self.first, method="web_media", kind="video")
        media = self.store.import_file(path, title="视频名称", origin=link)
        self.assertEqual(media["title"], "视频名称")
        self.assertEqual(media["status"], "WAITING_INPUT")
        page = self.store.import_text("网页", "网页正文", origin=self.other)
        self.assertEqual(page["versions"][0]["method"], "web_article")
        task = self.store.create_task(source_ids=[media["id"], page["id"]], purpose="联合提取")
        self.assertEqual(task["status"], "WAITING_INPUT")
        self.store.import_file(path, origin=dict(link, url="https://example.net/late"))
        self.store.add_transcript(media["id"], "字幕", "asr_transcript")
        ready = self.store.get_task(task["id"])
        self.assertEqual(ready["status"], "WAITING_RESULT")
        self.assertEqual([s["links"] for s in ready["sources"]], [[link], [self.other]])
        self.assertNotIn("example.net", self.store.task_packet(task["id"]))

    def test_explicit_version_pins_preview_instead_of_later_transcript_and_checks_retry(self):
        original = self.store.import_text("旧笔记", "预览正文")
        sid = original["id"]
        first = original["versions"][0]["id"]
        legacy = self.store.create_task(sid, "旧任务", creation_key="legacy")
        self.assertNotIn("链接只用于追溯", self.store.task_packet(legacy["id"]))
        latest = self.store.add_transcript(sid, "后续人工补充", "manual_transcript")["versions"][-1]["id"]
        self.store.import_text("新链接", "预览正文", origin=self.first)
        task = self.store.create_task(sid, "只蒸馏原文", creation_key="preview", pinned_version_id=first)
        self.assertEqual(task["source_version_id"], first)
        self.assertEqual(task["sources"][0]["source_version_id"], first)
        self.assertEqual([s["text"] for s in task["segments"]], ["预览正文"])
        packet = self.store.task_packet(task["id"])
        self.assertIn("链接只用于追溯", packet)
        self.assertNotIn("后续人工补充", packet)
        again = self.store.create_task(sid, "只蒸馏原文", creation_key="preview", pinned_version_id=first)
        self.assertEqual(again["id"], task["id"])
        with self.assertRaisesRegex(ValueError, "creation_key"):
            self.store.create_task(sid, "只蒸馏原文", creation_key="preview", pinned_version_id=latest)
        with self.assertRaisesRegex(ValueError, "creation_key"):
            self.store.create_task(sid, "旧任务", creation_key="legacy", pinned_version_id=first)
        self.assertEqual(self.store.create_task(sid, "默认")["source_version_id"], latest)

    def test_explicit_version_requires_one_linked_source_and_its_own_nonempty_version(self):
        link = self.store.import_text("网页", "甲", origin=self.first)
        plain = self.store.import_text("本地笔记", "乙")
        version = link["versions"][0]["id"]
        other = plain["versions"][0]["id"]
        sid, pid = link["id"], plain["id"]
        for ids, value in [([sid, pid], version), ([pid], other), ([sid], other),
                           ([sid], True), ([sid], 2**63), ([sid], 999)]:
            with self.subTest(ids=ids, value=value), self.assertRaises(ValueError):
                self.store.create_task(source_ids=ids, purpose="提炼", pinned_version_id=value)
        with self.store._transaction() as conn:
            conn.execute("DELETE FROM segments WHERE extraction_version_id=?", (version,))
        with self.assertRaises(ValueError):
            self.store.create_task(source_ids=[sid], purpose="提炼", pinned_version_id=version)
        self.assertEqual(self.store.list_tasks(), [])

    def test_purging_one_task_preserves_links_and_purging_source_removes_all_link_metadata(self):
        sid = self.store.import_text("标题", "已锁定正文", origin=self.first)["id"]
        old, kept = [self.store.create_task(sid, purpose)["id"] for purpose in ("一", "二")]
        self.store.manage_task_library(dict(action="trash", task_ids=[old]))
        self.store.manage_task_library(dict(action="purge", task_ids=[old], confirm="永久删除"))
        self.assertIn(self.first["url"], self.store.task_packet(kept))
        unreferenced = self.store.import_text("另一页", "另一段正文", origin=self.other)["id"]
        ids = [sid, unreferenced]
        self.store.manage_library(dict(action="trash", source_ids=ids))
        self.store.manage_library(dict(action="purge", source_ids=ids, confirm="永久删除"))
        self.assertNotIn(self.first["url"], self.store.task_packet(kept))
        self.assertIn("已锁定正文", self.store.task_packet(kept))
        with self.store._transaction() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM source_links").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM task_links").fetchone()[0], 0)
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())

    def test_bad_origin_does_not_create_records_or_files(self):
        for invalid in [{}, dict(self.first, url="javascript:void(0)"), dict(self.first, method="bogus")]:
            with self.assertRaises(ValueError):
                self.store.import_text("标题", "正文", origin=invalid)
        self.assertEqual(self.store.list_sources(), [])
        self.assertFalse(list(self.store.originals_dir.iterdir()))

    def test_link_write_failure_rolls_back_restore(self):
        sid = self.store.import_text("已有资料", "正文")["id"]
        self.store.manage_library(dict(action="trash", source_ids=[sid]))
        with self.store._transaction() as conn:
            conn.execute("""
                CREATE TRIGGER deny_link BEFORE INSERT ON source_links
                BEGIN SELECT RAISE(ABORT, 'link write failed'); END
            """)
        with self.assertRaisesRegex(Exception, "link write failed"):
            self.store.import_text("新标题", "正文", origin=self.first)
        self.assertTrue(self.store.get_source(sid)["trashed_at"])
        self.assertNotIn("links", self.store.get_source(sid))
