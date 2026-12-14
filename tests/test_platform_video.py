"""Offline player-shape tests. These are not live platform availability checks."""
import json
import unittest
from urllib.parse import quote

from distill.platform_video import resolve_platform


def script(name, obj):
    return ("<script>window." + name + " = " + json.dumps(obj) + "; futureCode()</script>").encode()


class PlatformTests(unittest.TestCase):
    yt = "https://www.youtube.com/watch?v=jfKfPfyJRdk"
    bili = "https://www.bilibili.com/video/BV1234567890/"
    sample = "https://cdn.example.org/clip.mp4"

    def test_youtube_language_and_audio(self):
        player = {
            "videoDetails": {"videoId": "jfKfPfyJRdk", "title": "标题", "shortDescription": "简介"},
            "captions": {"playerCaptionsTracklistRenderer": {"captionTracks": [
                {"languageCode": "en", "baseUrl": "https://example.org/en"},
                {"languageCode": "zh-Hans", "baseUrl": "https://example.org/sub?x=1&y=2"},
            ]}},
            "streamingData": {"formats": [
                {"url": "https://example.org/mute.mp4"}, {"audioChannels": 2, "url": self.sample}
            ]},
        }
        data = script("ytInitialPlayerResponse", player).replace(b"window.", b"var ")
        for url in (self.yt, "https://youtu.be/jfKfPfyJRdk", "https://m.youtube.com/shorts/jfKfPfyJRdk"):
            item = resolve_platform(data, url)
            self.assertEqual(item["media_url"], self.sample)
            self.assertEqual(item["subtitle_url"], "https://example.org/sub?x=1&y=2&fmt=json3")
            self.assertEqual(item["method"], "web_description")
            self.assertEqual(item["text"], "简介")
            self.assertTrue(item["warnings"])

    def test_youtube_no_login_or_cipher_or_mismatched_id(self):
        player = {"videoDetails": {"videoId": "jfKfPfyJRdk", "title": "片名"},
                  "streamingData": {"formats": [{"audioChannels": 2, "signatureCipher": "x"}],
                                    "adaptiveFormats": [{"url": self.sample}]}}
        data = script("ytInitialPlayerResponse", player)
        self.assertNotIn("media_url", resolve_platform(data, self.yt))
        self.assertNotIn("text", resolve_platform(data, self.yt))
        self.assertFalse(resolve_platform(data, self.yt.replace("jfKfPfyJRdk", "aaaaabbbbbb")))
        self.assertFalse(resolve_platform(data, self.yt.replace(".com", ".com.fake.org")))
        player["playabilityStatus"] = {"status": "LOGIN_REQUIRED"}
        self.assertFalse(resolve_platform(script("ytInitialPlayerResponse", player), self.yt))

    def test_bili_single_part_and_subtitle(self):
        data = script("__INITIAL_STATE__", {"videoData": {
            "bvid": "BV1234567890", "title": "课程", "desc": "本期介绍",
            "subtitle": {"list": [{"lan": "zh-CN", "subtitle_url": "//cdn.example.org/sub.json"}]}
        }}) + script("__playinfo__", {"data": {"format": "mp4", "durl": [{"url": self.sample}]}})
        item = resolve_platform(data, self.bili)
        self.assertEqual(item["media_url"], self.sample)
        self.assertEqual(item["subtitle_url"], "https://cdn.example.org/sub.json")
        self.assertEqual(item["kind"], "video")
        for key in ("media_url", "subtitle_url"):
            self.assertNotIn(key, resolve_platform(data, self.bili + "?p=2"))
        self.assertFalse(resolve_platform(data, self.bili.replace("BV1", "BV2")))

    def test_bili_no_partial_or_dash(self):
        state = script("__INITIAL_STATE__", {"videoData": {"aid": 1, "title": "分段课程"}})
        for player in ({"format": "mp4", "durl": [{"url": self.sample}] * 2},
                       {"dash": {"video": [{"baseUrl": self.sample}]}},
                       {"format": "mp4", "durl": [{"url": "https://example.org/list.m3u8"}]}):
            item = resolve_platform(state + script("__playinfo__", {"data": player}),
                                    "https://www.bilibili.com/video/av1")
            self.assertNotIn("media_url", item)

    def test_douyin_share_matches_id(self):
        items = [{"aweme_id": "42", "desc": "推荐视频", "video": {}},
                 {"aweme_id": "23", "desc": "示范动作", "video": {"play_addr": {
                     "url_list": ["javascript:fake", "http://127.0.0.1/a", self.sample]}}}]
        data = script("_ROUTER_DATA", {"loaderData": {"video_(id)/page": {"videoInfoRes": {"item_list": items}}}})
        item = resolve_platform(data, "https://www.iesdouyin.com/share/video/23/")
        self.assertEqual(item["text"], "示范动作")
        self.assertEqual(item["media_url"], self.sample)
        self.assertFalse(resolve_platform(data, "https://www.douyin.com/video/24"))

    def test_douyin_render(self):
        payload = {"page": {"aweme": {"detail": {"awemeId": "12", "video": {"playAddr": self.sample}}}}}
        data = ('<script id="RENDER_DATA" type="application/json">' + quote(json.dumps(payload)) + "</script>").encode()
        self.assertEqual(resolve_platform(data, "https://www.douyin.com/video/12")["media_url"], self.sample)

    def test_xiaohongshu_video_not_normal_note(self):
        note = {"type": "video", "desc": "视频简介",
                "video": {"media": {"stream": {"h264": [{"masterUrl": self.sample}]}}}}
        data = script("__INITIAL_STATE__", {"note": {"noteDetailMap": {"abc123": {"note": note}}}})
        url = "https://www.xiaohongshu.com/explore/abc123"
        self.assertEqual(resolve_platform(data, url)["media_url"], self.sample)
        self.assertFalse(resolve_platform(data.replace(b'"type": "video"', b'"type": "normal"'), url))

    def test_kuaishou_and_malformed_data(self):
        data = script("__APOLLO_STATE__", {"defaultClient": {
            "VisionVideoDetailPhoto:abc": {"photoUrl": self.sample, "caption": "简介"}
        }})
        url = "https://www.kuaishou.com/short-video/abc"
        self.assertEqual(resolve_platform(data, url)["media_url"], self.sample)
        for bad in (b"<script>window.__APOLLO_STATE__=someFunction()</script>",
                    b"<script>window.__APOLLO_STATE__={</script>", script("__APOLLO_STATE__", {"defaultClient": 4}),
                    b"<article>" + data.replace(b"<script>", b"<script src='not-loaded'>") + b"</article>"):
            self.assertFalse(resolve_platform(bad, url))
