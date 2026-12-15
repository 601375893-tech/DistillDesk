"""All library operations use a disposable store. Originals and pinned tasks stay intact."""
import sqlite3
from contextlib import closing
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from distill import Store
from test_core import valid_result


class LibraryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store(self.root)
        self.a = self.store.import_text("一个案例", "alpha example")["id"]
        self.b = self.store.import_text("另一个案例", "beta example")["id"]

    def do(self, action, **body):
        return self.store.manage_library(dict(body, action=action))

    def test_category_rename_clear_and_delete_keep_members_and_history(self):
        cat = self.do("create_category", name="  客服  ")["id"]
        self.assertEqual(self.do("categorize", category_id=cat, source_ids=[self.a, self.b, self.a]), {"count": 2})
        self.do("rename_category", category_id=cat, name="售后")
        self.do("categorize", category_id=None, source_ids=[self.a])
        snap = Store(self.root).library_snapshot()
        self.assertEqual(snap["categories"], [{"id": cat, "name": "售后"}])
        self.assertEqual([r["category_id"] for r in snap["sources"]], [None, cat])
        self.do("delete_category", category_id=cat)
        self.assertEqual([r["category_id"] for r in self.store.library_snapshot()["sources"]], [None, None])
        self.assertNotEqual(self.do("create_category", name="售后")["id"], cat)

    def test_multi_collection_and_idempotent_membership(self):
        one = self.do("create_collection", name="一", source_ids=[self.b, self.a, self.b])["id"]
        two = self.do("create_collection", name="二", source_ids=[self.a])["id"]
        self.do("rename_collection", collection_id=two, name="第二组")
        self.assertEqual(self.do("add_to_collection", collection_id=two, source_ids=[self.a, self.b]), {"count": 1})
        snap = Store(self.root).library_snapshot()
        self.assertEqual(snap["collections"], [
            {"id": one, "name": "一", "source_ids": [self.b, self.a]},
            {"id": two, "name": "第二组", "source_ids": [self.a, self.b]},
        ])
        self.assertEqual(snap["sources"][0]["collection_ids"], [one, two])
        self.do("delete_collection", collection_id=one)
        self.do("remove_from_collection", collection_id=two, source_ids=[self.a, self.b])
        snap = self.store.library_snapshot()
        self.assertEqual(snap["collections"][0]["source_ids"], [])
        self.assertEqual([s["collection_ids"] for s in snap["sources"]], [[], []])
        self.assertEqual(len(self.store.list_sources()), 2)

    def test_create_and_categorize_is_atomic(self):
        cat = self.do("create_and_categorize", name="新品", source_ids=[self.a, self.b])["id"]
        self.do("trash", source_ids=[self.b])
        before = self.store.library_snapshot()
        self.assertEqual([s["category_id"] for s in before["sources"]], [cat, cat])
        with self.assertRaisesRegex(ValueError, "回收站"):
            self.do("create_and_categorize", name="未创建", source_ids=[self.a, self.b])
        self.assertEqual(self.store.library_snapshot(), before)

    def test_trash_preserves_old_task_packet_export_and_membership(self):
        ids = [self.a, self.b]
        category = self.do("create_category", name="退货")["id"]
        self.do("categorize", category_id=category, source_ids=ids)
        group = self.do("create_collection", name="客服交接", source_ids=ids)["id"]
        request = dict(source_ids=ids, purpose="交接", creation_key="one-folder")
        task = self.store.create_task(**request)
        tid = task["id"]
        self.store.submit_result(tid, valid_result(task["segments"][0]))
        self.store.review_task(tid, "approve", "模拟审核", expected_version=1)
        path = Path(self.store.export_task(tid)["path"]) / "knowledge.md"
        original = Path(self.store.get_source(self.a)["path"])
        saved = (self.store.get_task(tid), self.store.task_packet(tid), original.read_bytes(), path.read_bytes())
        self.do("trash", source_ids=[self.a])
        self.assertEqual([s["id"] for s in self.store.list_sources()], [self.b])
        self.assertTrue(self.store.get_source(self.a)["trashed_at"])
        self.assertEqual(self.store.create_task(**request)["id"], tid)
        self.assertEqual(saved, (self.store.get_task(tid), self.store.task_packet(tid), original.read_bytes(), path.read_bytes()))
        for members in ([self.a], [self.b, self.a]):
            with self.assertRaisesRegex(ValueError, "回收站"):
                self.store.create_task(source_ids=members, purpose="新任务")
        with self.assertRaisesRegex(ValueError, "回收站"):
            self.store.add_transcript(self.a, "旁注", "manual_transcript")
        self.do("restore", source_ids=[self.a])
        row = self.store.library_snapshot()["sources"][0]
        self.assertEqual((row["category_id"], row["collection_ids"], row["task_count"]), (category, [group], 1))
        self.assertIsNone(row["trashed_at"])
        self.assertEqual(len(self.store.list_sources()), 2)

    def test_dedup_reimport_restores_files_and_pasted_text(self):
        path = self.root / "照片.PNG"
        path.write_bytes(b"image")
        file_id = self.store.import_file(path)["id"]
        self.do("trash", source_ids=[self.a, file_id])
        for sid, restored in (
            (file_id, self.store.import_file(path)),
            (self.a, self.store.import_text("名称不同", "alpha example")),
        ):
            self.assertEqual(restored["id"], sid)
            self.assertTrue(restored["restored_from_trash"])
            self.assertIsNone(restored["trashed_at"])
        self.assertNotIn("restored_from_trash", self.store.import_file(path))
        self.assertEqual(len(self.store.list_sources()), 3)

    def test_atomic_validation_and_no_name_collisions(self):
        cat = self.do("create_category", name="Tag")["id"]
        group = self.do("create_collection", name="Tag", source_ids=[self.b])["id"]
        self.do("trash", source_ids=[self.b])
        baseline = self.store.library_snapshot()
        for body in [
            None, [], {"action": []}, {"action": "purge", "source_ids": [self.a]},
            {"action": "create_category", "name": " ＴＡＧ "},
            {"action": "create_category", "name": " "},
            {"action": "rename_category", "category_id": cat, "name": "x" * 81},
            {"action": "create_collection", "name": "tag", "source_ids": [self.a]},
            {"action": "create_collection", "name": "错误", "source_ids": [self.a, self.b]},
            {"action": "create_collection", "name": "空白", "source_ids": []},
            {"action": "remove_from_collection", "collection_id": group, "source_ids": [self.b]},
            {"action": "add_to_collection", "collection_id": 999, "source_ids": [self.a]},
            {"action": "categorize", "source_ids": [self.a]},
            {"action": "categorize", "category_id": 0, "source_ids": [self.a]},
            {"action": "trash", "source_ids": [self.a, self.b]},
            {"action": "restore", "source_ids": [self.b, self.a]},
            {"action": "trash", "source_ids": [self.a, 999]},
            {"action": "trash", "source_ids": [self.a, True]},
            {"action": "trash", "source_ids": [2**80]},
            {"action": "trash", "source_ids": [self.a], "force": True},
        ]:
            with self.subTest(body=body), self.assertRaises(ValueError):
                self.store.manage_library(body)
        self.assertEqual(self.store.library_snapshot(), baseline)

    def test_kind_filter_uses_real_suffix_and_never_reads_original_content_in_snapshot(self):
        self.store.import_text("标题叫视频.mp4", "这是一份笔记")
        for filename in ("A.PNG", "B.mp3", "C.mOV", "D.docx", "E.md"):
            path = self.root / filename
            path.write_text(filename)
            self.store.import_file(path)
        rows = self.store.library_snapshot()["sources"]
        self.assertEqual([s["media_type"] for s in rows],
                         ["text", "text", "text", "image", "audio", "video", "document", "text"])
        self.assertTrue(all("segments" not in r and "versions" not in r for r in rows))
        self.assertEqual(rows[0]["segment_count"], 1)

    def test_legacy_sources_are_visible_and_large_batch_is_atomic(self):
        with self.store._transaction() as conn:
            conn.executemany(
                "INSERT INTO sources(sha256,title,kind,path,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                ((str(i), "资料", "text", "old.txt", "READY", "t", "t") for i in range(1000)),
            )
            for table in ("library_members", "library_collections", "library_items", "library_categories"):
                conn.execute("DROP TABLE " + table)
        self.store = Store(self.root)
        ids = [s["id"] for s in self.store.library_snapshot()["sources"]]
        self.assertEqual(len(ids), 1002)
        with self.assertRaises(ValueError):
            self.do("trash", source_ids=ids + [99999])
        self.assertEqual(len(self.store.list_sources()), len(ids))
        self.assertEqual(self.do("trash", source_ids=ids), {"count": len(ids)})
        self.assertFalse(self.store.list_sources())
        with closing(sqlite3.connect(self.store.db_path)) as conn, conn:
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())

    def test_parallel_organisers_cannot_duplicate_a_name(self):
        stores = [self.store, Store(self.root)]

        def create(store):
            try:
                return store.manage_library({"action": "create_category", "name": "交接"})
            except ValueError:
                return None

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(bool(r) for r in pool.map(create, stores)), 1)
        self.assertEqual(len(self.store.library_snapshot()["categories"]), 1)
