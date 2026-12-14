"""Two-step link import against a temporary workbench with offline HTTP fixtures."""
import unittest
from pathlib import Path
from unittest.mock import patch

import test_capabilities
import test_http
from distill import public_http

PREVIEW = "/api/links/preview"
IMPORT = "/api/import/link"
ARTICLE = "https://example.org/notes"
MOVIE = "https://example.org/clip.mp4"
MP4 = b"\0\0\0\x18ftypisom\0\0\x02\0isomiso2" + bytes(1024)
EVIDENCE = "按照退换货流程，先复核订单号，再核对商品规格。"


class LinkHTTPTests(unittest.TestCase):
    tearDown = test_http.HTTPTests.tearDown
    request = test_http.HTTPTests.request
    json_request = test_capabilities.EnterpriseHTTPTests.json_request

    def setUp(self):
        test_http.HTTPTests.setUp(self)
        self.pages = {
            ARTICLE: ("text/html", f"<title>售后培训</title><article>{EVIDENCE}</article>".encode()),
            MOVIE: ("video/mp4", MP4),
        }
        fetch = patch.object(public_http, "fetch", side_effect=self.offline_fetch)
        self.fetch = fetch.start()
        self.addCleanup(fetch.stop)
        dns = patch.object(public_http, "_resolve", side_effect=AssertionError("Unexpected DNS lookup"))
        dns.start()
        self.addCleanup(dns.stop)

    def offline_fetch(self, url, *, dest=None, probe=False, **kwargs):
        mime, content = self.pages[url]
        data = content[:512] if probe and mime == "video/mp4" else content
        if dest is not None:
            Path(dest).write_bytes(data)
        return public_http.Response(url, mime, "utf-8", data if dest is None else b"",
                                    len(data), len(content), {"content-type": mime})

    def preview(self, url=ARTICLE):
        return self.json_request(PREVIEW, {"url": url})

    def save(self, preview, **changes):
        fields = {key: preview[key] for key in ("token", "title", "text")}
        fields["mode"] = "text"
        return self.json_request(IMPORT, dict(fields, **changes))

    def test_preview_picks_the_link_out_of_a_share_message_without_saving_it(self):
        item = self.preview(f"【推荐】复制这条消息 {ARTICLE}。 打开查看")
        self.assertEqual(item["url"], ARTICLE)
        self.assertEqual(item["text"], EVIDENCE)
        self.assertEqual(item["kind"], "article")
        self.assertEqual(self.json_request("/api/library")["sources"], [])
        self.assertFalse(any(self.server.store.originals_dir.iterdir()))

    def test_invalid_or_multiple_links_do_not_initiate_fetch(self):
        for url in ("http://127.0.0.1/", "http://localhost/", f"{ARTICLE}\n{MOVIE}", "无链接"):
            with self.subTest(url=url):
                self.assertEqual(self.request(PREVIEW, {"url": url})[0], 400)
        self.fetch.assert_not_called()

    def test_preview_requires_the_local_session_before_fetching(self):
        self.assertEqual(self.request(PREVIEW, {"url": ARTICLE}, {"X-CSRF-Token": ""})[0], 403)
        self.fetch.assert_not_called()

    def test_distinct_previews_have_independent_single_use_tokens(self):
        first, second = self.preview(), self.preview()
        self.assertNotEqual(first["token"], second["token"])
        saved = self.save(first)
        status, _, _ = self.request(IMPORT, {"token": first["token"], "mode": "text",
                                             "title": "重放请求", "text": "不得收录这段新文字"})
        self.assertEqual(status, 400)
        self.assertEqual(self.save(second)["id"], saved["id"])

    def test_edited_body_is_attributed_as_manual_even_if_client_claims_automatic(self):
        saved = self.save(self.preview(), text="客服确认后先退回仓库，后续补充物流凭证。",
                          method="web_article", url="https://example.org/forged")
        self.assertEqual(saved["links"][0]["method"], "manual")
        self.assertEqual(saved["links"][0]["url"], ARTICLE)

    def test_product_identifiers_are_preserved_without_sharing_tokens(self):
        url = ARTICLE + "?id=213&token=private-session&utm_source=timeline"
        self.pages[url] = self.pages[ARTICLE]
        item = self.preview(url)
        self.assertEqual(item["url"], ARTICLE + "?id=213")
        saved = self.save(item)
        self.assertEqual(saved["links"][0]["url"], item["url"])

    def test_expired_preview_cannot_be_used_to_import(self):
        with patch("distill.links.PREVIEW_SECONDS", -1):
            item = self.preview()
        status, _, _ = self.request(IMPORT, {"token": item["token"], "mode": "text",
                                             "title": "过期预览", "text": EVIDENCE})
        self.assertEqual(status, 400)
        self.assertEqual(self.json_request("/api/sources"), [])

    def test_article_is_available_for_a_task_with_its_original_url(self):
        saved = self.save(self.preview())
        task = self.json_request("/api/tasks", {"source_id": saved["id"], "purpose": "整理售后流程"})
        self.assertEqual(task["status"], "WAITING_RESULT")
        status, body, _ = self.request("/api/tasks/%s/packet" % task["id"])
        self.assertEqual(status, 200)
        self.assertIn(ARTICLE, body.decode())
        self.assertIn(EVIDENCE, body.decode())

    def test_product_structured_data_can_be_saved_for_enterprise_distillation(self):
        url = "https://example.org/product"
        self.pages[url] = ("text/html", (
            '<script type="application/ld+json">{"@type":"Product","name":"运动上衣",'
            '"sku":"A102","offers":{"price":"169","priceCurrency":"CNY"}}</script>').encode())
        saved = self.save(self.preview(url))
        self.assertEqual(saved["links"][0]["method"], "web_product")
        task = self.json_request("/api/tasks", {"source_id": saved["id"], "purpose": "整理选品判断依据",
                                                "capability_category": "R04"})
        self.assertIn("169 CNY", task["segments"][0]["text"])
        self.assertEqual(task["capability_category"], "R04")

    def test_subtitles_are_imported_instead_of_a_video_description(self):
        url = "https://example.org/watch"
        self.pages[url] = ("text/html", (
            '<title>课程</title><meta name="description" content="课程宣传简介">'
            '<video><track kind="subtitles" src="/captions.vtt"></video>').encode())
        self.pages["https://example.org/captions.vtt"] = (
            "text/vtt", f"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n{EVIDENCE}\n".encode())
        saved = self.save(self.preview(url))
        self.assertEqual(saved["links"][0]["method"], "web_subtitles")
        self.assertIn(EVIDENCE, saved["segments"][0]["text"])
        self.assertNotIn("宣传简介", saved["segments"][0]["text"])

    def test_restricted_page_allows_manual_evidence_with_the_original_link(self):
        self.pages[ARTICLE] = ("text/html", "<title>请先登录</title><main>登录后查看</main>".encode())
        item = self.preview()
        self.assertTrue(item["warnings"])
        self.assertFalse(item["text"])
        saved = self.save(item, title="手动整理", text=EVIDENCE)
        self.assertEqual(saved["links"][0]["method"], "manual")
        self.assertEqual(saved["links"][0]["url"], ARTICLE)

    def test_a_title_alone_cannot_be_imported_as_evidence(self):
        self.pages[ARTICLE] = ("text/html", "<title>只有标题</title>".encode())
        item = self.preview()
        status, _, _ = self.request(IMPORT, {"token": item["token"], "mode": "text",
                                             "title": "只有标题", "text": ""})
        self.assertEqual(status, 400)
        self.assertEqual(self.json_request("/api/sources"), [])

    def test_bili_player_and_placeholder_are_not_video_evidence(self):
        url = "https://www.bilibili.com/video/BV12345678/"
        self.pages[url] = ("text/html", b'<meta property="og:type" content="video">'
                           b'<meta property="og:description" content="-">'
                           b'<meta property="og:video" content="https://player.bilibili.com/player.html">')
        item = self.preview(url)
        self.assertEqual(item["kind"], "video")
        self.assertFalse(item["text"])
        self.assertFalse(item["has_media"])
        self.assertEqual(item["method"], "manual")

    def test_immediate_task_can_pin_preview_after_deduplication(self):
        saved = self.save(self.preview())
        self.json_request("/api/sources/%s/transcript" % saved["id"],
                          {"text": "另一版本补充文字", "method": "cleaned_summary"})
        again = self.save(self.preview())
        self.assertEqual(again["id"], saved["id"])
        task = self.json_request("/api/tasks", {"source_id": again["id"], "purpose": "核对预览",
                                                "pinned_version_id": again["preview_version_id"]})
        self.assertEqual(task["segments"][0]["text"], EVIDENCE)

    def test_studio_previews_survive_dedup_other_sources_and_waiting_for_media(self):
        saved = self.save(self.preview())
        self.json_request("/api/sources/%d/transcript" % saved["id"],
                          {"text": "其他补录内容", "method": "cleaned_summary"})
        again = self.save(self.preview())
        note = self.json_request("/api/import/text", {"title": "笔记", "text": "核对售后政策"})
        pin = {"source_id": saved["id"], "version_id": again["preview_version_id"]}
        data = {"title": "培训", "purpose": "整理流程", "source_ids": [note["id"], saved["id"]],
                "link_previews": [pin]}
        for bad in ([pin, pin], [dict(pin, source_id=999)], [dict(pin, source_id=note["id"])],
                    [dict(pin, version_id=True)], [dict(pin, version_id=note["versions"][0]["id"])], {}):
            self.assertEqual(self.request("/api/tasks", dict(data, link_previews=bad))[0], 400)
        knowledge = self.json_request("/api/tasks", data)
        self.assertEqual([s["text"] for s in knowledge["segments"]], ["核对售后政策", EVIDENCE])
        with patch.object(self.server.extractions, "start"):
            media = self.save(self.preview(MOVIE), mode="media")
        data.update(project={"mode": "C"}, creation_key="pin-group")
        data["source_ids"].append(media["id"])
        pending = self.json_request("/api/tasks", data)
        self.assertEqual(pending["status"], "WAITING_INPUT")
        self.assertEqual(self.json_request("/api/tasks", data)["id"], pending["id"])
        self.json_request("/api/sources/%d/transcript" % media["id"],
                          {"text": "视频转写", "method": "manual_transcript"})
        ready = self.json_request("/api/tasks/%d" % pending["id"])
        self.assertEqual(ready["status"], "WAITING_RESULT")
        self.assertEqual([s["text"] for s in ready["segments"]], ["核对售后政策", EVIDENCE, "视频转写"])
        self.assertEqual(self.json_request("/api/tasks", data)["id"], pending["id"])

    def test_media_download_and_extraction_begin_only_after_confirmation(self):
        with patch.object(self.server.extractions, "start") as start:
            item = self.preview(MOVIE)
            self.assertTrue(item["has_media"])
            self.assertFalse(item["text"])
            self.assertTrue(self.fetch.call_args.kwargs["probe"])
            start.assert_not_called()
            saved = self.save(item, mode="media", title="短视频原件")
            start.assert_called_once_with(saved["id"])
        self.assertEqual(Path(saved["path"]).read_bytes(), MP4)
        self.assertEqual(saved["links"][0]["method"], "web_media")

    def test_download_replaced_by_login_page_is_not_submitted_for_extraction(self):
        item = self.preview(MOVIE)
        self.pages[MOVIE] = ("video/mp4", b"<html>login required</html>")
        with patch.object(self.server.extractions, "start") as start:
            status, _, _ = self.request(IMPORT, {"token": item["token"], "mode": "media",
                                                 "title": "待验证", "text": ""})
            self.assertEqual(status, 400)
            start.assert_not_called()
        self.assertEqual(self.json_request("/api/sources"), [])

    def test_video_task_waits_for_evidence_then_uses_the_transcript(self):
        with patch.object(self.server.extractions, "start"):
            saved = self.save(self.preview(MOVIE), mode="media", title="客服培训")
        task = self.json_request("/api/tasks", {"source_ids": [saved["id"]], "purpose": "提取培训话术"})
        self.assertEqual(task["status"], "WAITING_INPUT")
        base = "/api/tasks/%s" % task["id"]
        self.json_request("/api/sources/%s/transcript" % saved["id"],
                          {"text": EVIDENCE, "method": "manual_transcript"})
        self.assertEqual(self.json_request(base)["status"], "WAITING_RESULT")
        self.assertIn(EVIDENCE, self.request(base + "/packet")[1].decode())


if __name__ == "__main__":
    unittest.main()
