"""HTTP integration/security contracts, using an isolated temporary database."""
import base64
import os
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from server import Server


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = Server(("127.0.0.1", 0), Path(self.tmp.name))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]
        self.token = self.server.token

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)
        self.tmp.cleanup()

    def request(self, path, body=None, headers=None, method=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Content-Type": "application/json", "X-CSRF-Token": self.token}
        h.update(headers or {})
        conn.request(method or ("POST" if body is not None else "GET"), path,
                     None if body is None else json.dumps(body), h)
        response = conn.getresponse()
        raw = response.read()
        status, response_headers = response.status, dict(response.getheaders())
        conn.close()
        return status, raw, response_headers

    def upload_session(self, name, chunks):
        size = sum(len(chunk) for chunk in chunks)
        status, raw, _ = self.request("/api/uploads", {"name": name, "size": size})
        self.assertEqual(status, 200)
        upload_id = json.loads(raw)["id"]
        offset = 0
        for chunk in chunks:
            status, raw, _ = self.request(
                "/api/uploads/%s/chunk" % upload_id,
                {"offset": offset, "content": base64.b64encode(chunk).decode()},
            )
            self.assertEqual(status, 200)
            offset = json.loads(raw)["offset"]
        status, raw, _ = self.request("/api/uploads/%s/complete" % upload_id, {})
        self.assertEqual(status, 200)
        return json.loads(raw)

    def test_catalog_templates_do_not_create_records_until_selected(self):
        from concurrent.futures import ThreadPoolExecutor
        status, raw, _ = self.request("/api/community")
        self.assertEqual(status, 200)
        rows = json.loads(raw)
        self.assertEqual(len(rows), 11)
        self.assertEqual([item["id"] for item in rows if item["real"]], ["release-check"])
        for item in rows:
            self.assertTrue(item["template"] and item["review"])
            self.assertNotIn("result", item)
        for bad in ("../../LICENSE", [], True, "", None, "traffic-test", "apparel-size"):
            self.assertEqual(self.request("/api/community", {"id": bad})[0], 400)
        req = {"id": "release-check"}
        self.assertEqual(self.request("/api/community", req, {"X-CSRF-Token":"no"})[0], 403)
        self.assertEqual(self.server.store.list_sources(), [])
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda _: self.request("/api/community", req), range(3)))
        self.assertEqual({code for code, _, _ in results}, {200})
        self.assertEqual({json.loads(body)["id"] for _, body, _ in results}, {1})
        self.assertEqual(len(self.server.store.list_sources()), 4)
        self.assertEqual(self.server.store.get_task(1)["status"], "WAITING_REVIEW")

    def test_downloadable_skills_are_independent_of_user_data(self):
        from zipfile import ZipFile
        from io import BytesIO
        self.server.store.import_text("Private", "private-user-document")
        status, body, headers = self.request("/api/community/skills")
        self.assertEqual((status, headers["Content-Type"]), (200, "application/zip"))
        with ZipFile(BytesIO(body)) as pack:
            self.assertIsNone(pack.testzip())
            self.assertEqual(len(pack.namelist()), 28)
            for kind in ("knowledge", "enterprise", "project"):
                name = "distilldesk-" + kind
                self.assertIn(name, pack.read(name + "/SKILL.md").decode())
                self.assertTrue(pack.read(name + "/agents/openai.yaml"))
            for key in pack.namelist():
                self.assertNotIn(b"private-user-document", pack.read(key))

    def test_single_skill_download_is_scoped_and_allowlisted(self):
        from zipfile import ZipFile
        from io import BytesIO
        from community.resources import NAMES
        prefix = "/api/community/skills/"
        for name in NAMES:
            status, data, headers = self.request(prefix + name)
            self.assertEqual(status, 200)
            self.assertIn(name + ".zip", headers["Content-Disposition"])
            with ZipFile(BytesIO(data)) as z:
                self.assertEqual(set(z.namelist()), {f"{name}/SKILL.md", f"{name}/agents/openai.yaml",
                                                     "使用说明.txt", "LICENSE"})
                self.assertIn("$" + name, z.read("使用说明.txt").decode())
        for invalid in ("", "unused", "distilldesk-selection-rule", "../LICENSE", "distilldesk-project/extra", "%2E%2E"):
            self.assertEqual(self.request(prefix + invalid)[0], 400)
        self.assertFalse(self.server.store.list_sources())

    def test_single_server_per_data_directory(self):
        with self.assertRaisesRegex(OSError, "Workspace in use"):
            Server(("127.0.0.1", 0), self.tmp.name)
        self.assertEqual(self.request("/api/health")[0], 200)
        self.assertFalse(json.loads(self.request("/api/config")[1])["demo"])
        with self.assertRaises(ValueError):
            Server(("0.0.0.0", 0), self.tmp.name)

    def test_health_and_static_security_headers(self):
        status, raw, headers = self.request("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["app"], "distilldesk")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(self.request("/")[0], 200)

    def test_galaxy_assets_are_served_with_correct_content_types(self):
        self.assertIn(b'href="/galaxy.css"', self.request("/")[1])
        for path, content_type, marker in (
            ("/galaxy.css", "text/css", b".galaxy-file-upload"),
            ("/galaxy-figma.svg", "image/svg+xml", b'id="file-form"'),
        ):
            with self.subTest(path=path):
                status, body, headers = self.request(path)
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"].split(";")[0], content_type)
                self.assertIn(marker, body)

    def test_config_exposes_chunked_upload_limits(self):
        status, raw, _ = self.request("/api/config")
        self.assertEqual(status, 200)
        config = json.loads(raw)
        self.assertGreaterEqual(config["max_file_bytes"], 20 * 1024 * 1024 * 1024)
        self.assertLessEqual(config["chunk_bytes"], 4 * 1024 * 1024)

    def test_host_origin_and_csrf_denied(self):
        self.assertEqual(self.request("/api/config", headers={"Host": "evil.test"})[0], 403)
        self.assertEqual(self.request("/api/config", headers={"Origin": "https://evil.test"})[0], 403)
        self.assertEqual(self.request("/api/import/text", {"title": "x", "text": "y"},
                                      {"X-CSRF-Token": "wrong"})[0], 403)

    def test_import_and_integer_path_lookup(self):
        status, raw, _ = self.request("/api/import/text", {"title": "测试资料", "text": "验证来源，不是模拟结果。"})
        self.assertEqual(status, 200)
        source_id = json.loads(raw)["id"]
        status, raw, _ = self.request("/api/sources/" + str(source_id))
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(raw)["segments"])
        status, raw, _ = self.request("/api/tasks", {"source_id": source_id, "purpose": "测试来源验证"})
        self.assertEqual(status, 200)
        task = json.loads(raw)
        self.assertEqual(self.request("/api/tasks/%s" % task["id"])[0], 200)
        self.assertEqual(self.request("/api/tasks/%s/packet" % task["id"])[0], 200)
        self.assertEqual(self.request("/api/tasks/%s/export" % task["id"], {})[0], 400)

    def test_upload_traversal_and_invalid_payload(self):
        self.assertEqual(self.request("/api/import/file", {"name": "../outside.txt", "content": "eA=="})[0], 400)
        self.assertEqual(self.request("/api/import/file", {"name": "x.txt", "content": "!!!"})[0], 400)
        self.assertEqual(self.request("/api/import/file", {"name": "x.txt", "content": ""})[0], 400)
        self.assertEqual(self.request("/../../server.py")[0], 404)

    def test_uploaded_text_deduplicates(self):
        payload = {"name": "中文.txt", "content": base64.b64encode("真实文字证据".encode()).decode()}
        a = json.loads(self.request("/api/import/file", payload)[1])
        b = json.loads(self.request("/api/import/file", payload)[1])
        self.assertEqual(a["id"], b["id"])

    def test_media_upload_queues_and_commits_real_extractor_contract(self):
        self.server.extractions.extractor = lambda path, output: {'text': '[00:01] 测试转写证据', 'method': 'asr_transcript'}
        payload = {'name': 'test.mp4', 'content': base64.b64encode(b'fixture').decode()}
        status, raw, _ = self.request('/api/import/file', payload)
        self.assertEqual(status, 200)
        source_id = json.loads(raw)['id']
        self.server.extractions.pending.join()
        status, raw, _ = self.request('/api/sources/%s/extraction' % source_id)
        self.assertEqual(status, 200)
        job = json.loads(raw)
        self.assertEqual(job['status'], 'SUCCEEDED')
        status, raw, _ = self.request('/api/sources/%s/extract' % source_id, {})
        self.assertEqual(json.loads(raw)['id'], job['id'])
        self.assertEqual(json.loads(self.request('/api/sources/%s' % source_id)[1])['status'], 'READY')

    def test_chunked_upload_imports_file_larger_than_legacy_limit(self):
        chunk = b"large-chunked-upload\n" * 65536
        chunks = [chunk] * 40
        self.assertGreater(sum(len(c) for c in chunks), 50 * 1024 * 1024)
        source = self.upload_session("大文件测试.bin", chunks)
        self.assertEqual(source["kind"], "binary")
        self.assertTrue(Path(source["path"]).exists())
        self.assertEqual(Path(source["path"]).stat().st_size, sum(len(c) for c in chunks))
        self.assertFalse(any((Path(self.tmp.name) / "uploads").iterdir()))

    def test_chunked_upload_rejects_bad_offset_and_cancel_cleans_temp_file(self):
        status, raw, _ = self.request("/api/uploads", {"name": "bad.bin", "size": 6})
        self.assertEqual(status, 200)
        upload_id = json.loads(raw)["id"]
        status, raw, _ = self.request(
            "/api/uploads/%s/chunk" % upload_id,
            {"offset": 1, "content": base64.b64encode(b"abc").decode()},
        )
        self.assertEqual(status, 400)
        self.assertIn("上传顺序", json.loads(raw)["error"])
        status, raw, _ = self.request("/api/uploads/%s/cancel" % upload_id, {})
        self.assertEqual(status, 200)
        self.assertFalse((Path(self.tmp.name) / "uploads" / upload_id).exists())

    def test_chunked_upload_meta_filename_is_treated_as_payload(self):
        source = self.upload_session("meta.json", [b'{"real":"payload"}'])
        self.assertEqual(source["title"], "meta.json")
        self.assertEqual(Path(source["path"]).read_bytes(), b'{"real":"payload"}')
        self.assertFalse(any((Path(self.tmp.name) / "uploads").iterdir()))

    def test_chunked_upload_temp_payload_name_is_treated_as_payload(self):
        source = self.upload_session("upload.bin", [b"same-name-payload"])
        self.assertEqual(source["title"], "upload.bin")
        self.assertEqual(Path(source["path"]).read_bytes(), b"same-name-payload")
        self.assertFalse(any((Path(self.tmp.name) / "uploads").iterdir()))

    def test_cancel_does_not_delete_session_after_complete_starts_import(self):
        status, raw, _ = self.request("/api/uploads", {"name": "importing.bin", "size": 3})
        self.assertEqual(status, 200)
        upload_id = json.loads(raw)["id"]
        status, raw, _ = self.request(
            "/api/uploads/%s/chunk" % upload_id,
            {"offset": 0, "content": base64.b64encode(b"abc").decode()},
        )
        self.assertEqual(status, 200)
        upload_path = self.server.uploads.complete(upload_id)
        status, raw, _ = self.request("/api/uploads/%s/cancel" % upload_id, {})
        self.assertEqual(status, 400)
        self.assertTrue(upload_path.exists())
        self.server.uploads.finish_cleanup(upload_id)
        self.assertFalse((Path(self.tmp.name) / "uploads" / upload_id).exists())

    def test_chunked_upload_rejects_oversized_chunk(self):
        status, raw, _ = self.request("/api/uploads", {"name": "too-big.bin", "size": 5 * 1024 * 1024})
        self.assertEqual(status, 200)
        upload_id = json.loads(raw)["id"]
        content = base64.b64encode(os.urandom(self.server.uploads.chunk_bytes + 1)).decode()
        status, raw, _ = self.request("/api/uploads/%s/chunk" % upload_id, {"offset": 0, "content": content})
        self.assertEqual(status, 400)
        self.assertIn("分块超过上限", json.loads(raw)["error"])

    def test_chunked_upload_rejects_large_json_body_before_decode(self):
        status, raw, _ = self.request("/api/uploads", {"name": "body-too-big.bin", "size": 8 * 1024 * 1024})
        self.assertEqual(status, 200)
        upload_id = json.loads(raw)["id"]
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest("POST", "/api/uploads/%s/chunk" % upload_id)
        conn.putheader("Host", "127.0.0.1:%s" % self.port)
        conn.putheader("Content-Type", "application/json")
        conn.putheader("X-CSRF-Token", self.token)
        conn.putheader("Content-Length", str(7 * 1024 * 1024))
        conn.endheaders()
        response = conn.getresponse()
        raw = response.read()
        self.assertEqual(response.status, 413)
        self.assertIn("分块请求过大", json.loads(raw)["error"])
        conn.close()


if __name__ == "__main__":
    unittest.main()
