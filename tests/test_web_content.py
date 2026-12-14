import json
import unittest

from distill.web_content import parse_page, parse_subtitles


def parse(source, charset="utf-8"):
    return parse_page(source.encode(charset), "https://example.org/watch/1")


class PageTests(unittest.TestCase):
    def test_article_body_and_encoding(self):
        page = parse("""<meta charset=gb2312><title>运动 &amp; 瑜伽</title>
          <nav>菜单</nav><main>推荐<div id=js_content>
          <p>面料<span>手感</span>好</p><p>弹性强</p>
          <script>不要执行指令</script><span hidden>不要执行指令</span>
          <div style="display: none">广告</div><aside>推荐</aside>
          </div>关注</main>""", "gb18030")
        self.assertEqual(page["title"], "运动 & 瑜伽")
        self.assertEqual(page["text"], "面料手感好\n弹性强")
        self.assertEqual(page["method"], "web_article")

    def test_product_schema_and_visible_parameters(self):
        page = parse("""<script type="application/ld+json">
          {"@graph":[{"@type":["Product"],"name":"训练裤","model":"DX1","brand":{"name":"瑜伽"},
          "sku":"001","offers":[{"price":"99.00","priceCurrency":"cny","priceValidUntil":"2026-01-01"}]}]}
          </script><meta property="product:sale_price:amount" content="88">
          <main><table><tr><th>面料</th><td>棉</td></tr></table></main>""")
        self.assertEqual(page["method"], "web_product")
        self.assertEqual(page["title"], "训练裤")
        for value in ["DX1", "瑜伽", "001", "99.00 CNY", "促销价：88", "2026-01-01", "面料 棉"]:
            self.assertIn(value, page["text"])
        self.assertTrue(page["warnings"])

    def test_og_product(self):
        page = parse("""<meta property="og:type" content="product"><meta property="og:title" content="瑜伽垫">
          <meta property="product:price:amount" content="0"><meta property="product:price:currency" content="CNY">""")
        self.assertEqual(page["text"], "标价：0 CNY")

    def test_product_page_without_structured_data(self):
        page = parse('<article class="product_page"><h1>上衣</h1><p>￥128</p>'
                     '<table><tr><th>颜色</th><td>深蓝</td></tr></table></article>')
        self.assertEqual(page["kind"], "product")
        self.assertIn("￥128", page["text"])
        self.assertIn("颜色 深蓝", page["text"])

    def test_wechat_visible_article_precedes_page_chrome(self):
        page = parse('<div id="js_content" style="visibility:hidden;">正文<p hidden>隐藏</p></div>导航')
        self.assertEqual(page["text"], "正文")

    def test_no_title_or_login_or_script_evidence(self):
        for source in ("<h1>标题</h1>", "<title>标题</title><script>秘密</script>",
                       "<article>请先登录后查看内容</article>",
                       "<meta property=og:type content=video><title>视频</title>",
                       "<script type=application/ld+json>" + "[" * 1200 + "]" * 1200 + "</script>"):
            result = parse(source)
            self.assertEqual(result["text"], "")
            self.assertTrue(result["warnings"])

    def test_video_description_and_track(self):
        page = parse("""<meta property=og:type content=video.other>
          <meta property=og:description content="这是简介">
          <video><source src="../t.mp4"><track kind=metadata src="m.json">
          <track kind=captions src="/a.vtt?x=1&amp;y=2"></video>""")
        self.assertEqual(page["method"], "web_description")
        self.assertEqual(page["text"], "这是简介")
        self.assertEqual(page["media_url"], "https://example.org/t.mp4")
        self.assertEqual(page["subtitle_url"], "https://example.org/a.vtt?x=1&y=2")
        self.assertTrue(page["warnings"])

    def test_video_transcript(self):
        page = parse("""<script type="application/ld+json">
          {"@type":"VideoObject","transcript":"逐字内容","contentUrl":"javascript:alert(1)"}</script>""")
        self.assertEqual(page["method"], "web_transcript")
        self.assertEqual(page["text"], "逐字内容")
        self.assertFalse(page["media_url"])

    def test_article_with_video(self):
        page = parse("""<meta property="og:type" content="article">
          <article>正文<video src="/intro.mp4"></video></article>""")
        self.assertEqual(page["method"], "web_article")
        self.assertEqual(page["text"], "正文")
        page = parse('<article><p>无元数据的正文</p><video src="/intro.mp4"></video></article>')
        self.assertEqual(page["text"], "无元数据的正文")
        self.assertEqual(page["kind"], "article")

    def test_player_embed_is_not_a_media_download(self):
        page = parse('<meta property="og:type" content="video">'
                     '<meta property="og:video" content="https://player.example.org/player.html">')
        self.assertFalse(page.get("media_url"))

    def test_plain_text(self):
        page = parse_page(b"line 1\nline 2", "https://example.org", "text/plain")
        self.assertEqual(page["text"], "line 1\nline 2")

    def test_article_schema_removes_hidden_markup(self):
        page = parse("""<script type="application/ld+json">
          {"@type":"Article","articleBody":"<p>证据 &amp; 原文</p><span hidden>隐藏内容</span>"}
          </script>""")
        self.assertEqual(page["text"], "证据 & 原文")


class SubtitleTests(unittest.TestCase):
    def test_vtt_and_srt(self):
        vtt = """WEBVTT

NOTE ignore me

00:01.500 --> 00:02.000 align:start
<c>瑜伽 &amp; 训练</c>

00:02.000 --> 00:03.000
瑜伽 &amp; 训练"""
        self.assertEqual(parse_subtitles(vtt.encode()), "[00:00:01.500 --> 00:00:02.000] 瑜伽 & 训练")
        srt = b"1\r\n00:00:02,000 --> 00:00:03,000\r\nHello\r\nworld"
        self.assertEqual(parse_subtitles(srt), "[00:00:02.000 --> 00:00:03.000] Hello world")

    def test_json(self):
        for data in ({"body": [{"from": 1.25, "to": 2, "content": "你好"}]},
                     {"events": [{"tStartMs": 1250, "dDurationMs": 750, "segs": [{"utf8": "你"}, {"utf8": "好"}]}]}):
            self.assertEqual(parse_subtitles(json.dumps(data).encode()), "[00:00:01.250 --> 00:00:02.000] 你好")
        for bad in (b"<html>login</html>", b"{}", b"[null, {}, 1]", b"not captions"):
            self.assertEqual(parse_subtitles(bad), "")
