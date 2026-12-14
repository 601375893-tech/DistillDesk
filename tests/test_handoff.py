import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from distill import Store, handoff
from test_capabilities import judgment_result
from test_core import valid_result


class HandoffTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "资料 甲"
        self.store = Store(self.root)
        source = self.store.import_text("记录", "工单有待回访，交主管核对")
        self.task = self.store.create_task(source["id"], "识别转交条件", capability_category="R04")
        self.packet = self.store.task_packet(self.task["id"])

    def prepare(self):
        return handoff.prepare(self.root, self.task, self.packet)

    def read(self):
        return handoff.read_result(self.root, self.task, self.packet)

    def test_idempotent_roundtrip_and_read_only_preview(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            copies = list(pool.map(lambda _: self.prepare(), range(6)))
        first = copies[0]
        self.assertTrue(all(item == first for item in copies))
        packet = Path(first["packet_path"])
        draft = Path(first["result_path"])
        self.assertEqual(packet.read_text(), self.packet)
        self.assertEqual(packet.stat().st_mode & 0o777, 0o400)
        self.assertEqual(packet.parent.stat().st_mode & 0o777, 0o700)
        self.assertIn(str(packet), first["instruction"])
        self.assertNotIn("工单有待回访", first["instruction"])
        self.assertFalse(draft.exists())
        with self.assertRaisesRegex(ValueError, "result.json"):
            self.read()
        value = judgment_result(self.task)
        draft.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8-sig")
        self.assertEqual(first, self.prepare())
        self.assertEqual(self.read(), value)
        self.assertIsNone(self.store.get_task(self.task["id"])["result"])
        new_task = self.store.submit_result(self.task["id"], value)
        with self.assertRaises(ValueError):
            handoff.read_result(self.root, new_task, self.packet)
        changed = handoff.prepare(self.root, new_task, self.packet)
        self.assertNotEqual(changed["result_path"], first["result_path"])
        self.assertEqual(json.loads(draft.read_text(encoding="utf-8-sig")), value)

    def test_rejects_foreign_packet_or_invalid_result(self):
        with self.assertRaises(ValueError):
            self.read()
        self.assertFalse((self.root / "handoffs").exists())
        draft = Path(self.prepare()["result_path"])
        for invalid in (b"[]", b"{", b"\xff", b'{"x":1,"x":2}', b'{"bad":Infinity}',
                        b'{"bad":1e9999,"schema_version":"enterprise.v1","capability_category":"R04"}',
                        br'{"bad":"\ud800","schema_version":"enterprise.v1","capability_category":"R04"}',
                        b'{"schema_version":"enterprise.v2","capability_category":"R04"}',
                        b'{"schema_version":"enterprise.v1","capability_category":"R01"}'):
            draft.write_bytes(invalid)
            with self.assertRaises(ValueError):
                self.read()
        with draft.open("wb") as stream:
            stream.truncate(handoff.MAX_RESULT_BYTES + 1)
        with self.assertRaisesRegex(ValueError, "8 MiB"):
            self.read()
        with self.assertRaises(ValueError):
            handoff.read_result(self.root, self.task, self.packet + "变更")
        for key, replacement in (("id", "../"), ("id", False), ("version", -1), ("status", "APPROVED")):
            with self.assertRaises(ValueError):
                handoff.prepare(self.root, dict(self.task, **{key: replacement}), self.packet)

    def test_refuses_links_and_changed_packet(self):
        external = self.root.parent / "unused"
        external.mkdir()
        private = external / "result.json"
        private.write_text("other contents")
        base = self.root / "handoffs"
        base.symlink_to(external, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.prepare()
        base.unlink()
        first = self.prepare()
        draft, packet = Path(first["result_path"]), Path(first["packet_path"])
        for link in (draft.symlink_to, lambda p: os.link(p, draft)):
            link(private)
            with self.assertRaises(ValueError):
                self.read()
            with self.assertRaises(ValueError):
                self.prepare()
            draft.unlink()
        packet.unlink()
        packet.symlink_to(private)
        with self.assertRaises(ValueError):
            self.prepare()
        packet.unlink()
        packet.write_text("changed")
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertEqual(packet.read_text(), "changed")
        self.assertEqual(private.read_text(), "other contents")

    def test_ordinary_task_format(self):
        task = self.store.create_task(self.task["source_id"], "通用提炼")
        packet = self.store.task_packet(task["id"])
        paths = handoff.prepare(self.root, task, packet)
        result = valid_result(task["segments"][0])
        Path(paths["result_path"]).write_text(json.dumps(result))
        self.assertEqual(handoff.read_result(self.root, task, packet), result)
