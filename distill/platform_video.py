"""Read known, public player JSON embedded in video pages. Never run page code.

Only accept the requested video's ID. No recommendation feeds, API calls, signed
cipher decoding, playlist stitching or login cookies. Callers must still validate
DNS, redirects and payloads before using any returned link.
"""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, unquote, urlsplit

from .public_http import normalize_url
from .web_content import _clean, _decode

_ASSIGN = re.compile(
    r"^\s*(?:;\s*)?(?:(?:var|let|const)\s+|window\.)?"
    r"(ytInitialPlayerResponse|__INITIAL_STATE__|__playinfo__|_ROUTER_DATA|__APOLLO_STATE__)\s*=\s*"
)


class _Players(HTMLParser):
    def __init__(self):
        super().__init__()
        self.state = {}
        self.script = None

    def handle_starttag(self, tag, attrs):
        if tag == "script" and "src" not in dict(attrs):
            self.script = dict(attrs).get("id") or ""

    def handle_endtag(self, tag):
        if tag == "script":
            self.script = None

    def handle_data(self, data):
        if self.script is None or len(data) > 3_000_000:
            return
        if self.script == "RENDER_DATA":
            key, raw = self.script, unquote(data.strip())
        elif match := _ASSIGN.match(data):
            key, raw = match[1], data[match.end():]
        else:
            return
        if key in self.state or not raw.startswith("{"):
            return
        try:
            item, _ = json.JSONDecoder().raw_decode(raw)
            self.state[key] = item
        except (ValueError, RecursionError):
            pass


def _get(node, *keys):
    for key in keys:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _rows(value):
    return [x for x in value[:64] if isinstance(x, dict)] if isinstance(value, list) else []


def _link(value):
    if isinstance(value, str):
        try:
            url = normalize_url("https:" + value if value.startswith("//") else value)
            if not urlsplit(url).path.lower().endswith((".m3u8", ".mpd", ".m4s")):
                return url
        except ValueError:
            pass
    return ""


def _result(title, description, media="", subtitle=""):
    title, text = _clean(title)[:300], _clean(description)
    if not any((title, text, media, subtitle)):
        return {}
    result = {"kind": "video", "warnings": []}
    if title:
        result["title"] = title
    if text and text != title:
        result.update(text=text, method="web_description")
        result["warnings"].append("仅提取视频页面简介，未获取字幕、声音或画面证据。")
    if media:
        result["media_url"] = media
    if subtitle:
        result["subtitle_url"] = subtitle
    return result


def _subtitle(rows, language_key, link_key):
    for track in sorted(_rows(rows), key=lambda t: (
            not _clean(t.get(language_key)).lower().startswith("zh"), t.get("kind") == "asr")):
        url = _link(track.get(link_key))
        if url:
            return url
    return ""


def _youtube(state, video_id):
    player = state.get("ytInitialPlayerResponse")
    info = _get(player, "videoDetails")
    if (_get(info, "videoId") != video_id or info.get("isPrivate")
            or _get(player, "playabilityStatus", "status") not in (None, "OK")):
        return {}
    tracks = _get(player, "captions", "playerCaptionsTracklistRenderer", "captionTracks")
    sub = _subtitle(tracks, "languageCode", "baseUrl")
    if sub and "fmt" not in parse_qs(urlsplit(sub).query):
        sub += ("&" if "?" in sub else "?") + "fmt=json3"
    media = ""
    for item in _rows(_get(player, "streamingData", "formats")):
        # Progressive formats with an audio track only, never adaptive video-only streams.
        if (item.get("audioQuality") or item.get("audioChannels")) and not item.get("drmFamilies"):
            media = _link(item.get("url"))
            if media:
                break
    return _result(info.get("title"), info.get("shortDescription"), media, sub)


def _bilibili(state, video_id, page):
    info = _get(state, "__INITIAL_STATE__", "videoData")
    if not isinstance(info, dict) or video_id not in (info.get("bvid"), "av" + _clean(info.get("aid"))):
        return {}
    player = _get(state, "__playinfo__", "data")
    sub = _subtitle(_get(info, "subtitle", "list"), "lan", "subtitle_url")
    media = ""
    # Multi-part videos need per-part metadata. Never attribute part one to another part.
    if page != "1" or len(_rows(info.get("pages"))) > 1:
        return _result(info.get("title"), info.get("desc"))
    files = _get(player, "durl")
    if (isinstance(files, list) and len(files) == 1
            and _clean(player.get("format")).lower().startswith("mp4")):
        media = _link(_get(files[0], "url"))
    return _result(info.get("title"), info.get("desc"), media, sub)


def _douyin(state, video_id):
    # Only consider a video detail object with a matching ID, not suggested items.
    loaders = _get(state, "_ROUTER_DATA", "loaderData")
    render = state.get("RENDER_DATA")
    for root in (loaders, render):
        if not isinstance(root, dict):
            continue
        for node in root.values():
            items = _rows(_get(node, "videoInfoRes", "item_list"))
            items.extend((_get(node, "aweme", "detail"), _get(node, "awemeDetail")))
            for item in items:
                if not isinstance(item, dict) or _clean(item.get("aweme_id") or item.get("awemeId")) != video_id:
                    continue
                video = item.get("video")
                if not isinstance(video, dict) or video.get("isMute") or video.get("is_mute"):
                    continue
                links = _get(video, "play_addr", "url_list") or _get(video, "playAddr", "urlList")
                if not isinstance(links, list):
                    links = [video.get("playAddr")]
                media = next((url for v in links[:16] if (url := _link(v))), "")
                return _result(item.get("title"), item.get("desc"), media)
    return {}


def resolve_platform(data: bytes, url: str, charset=None) -> dict:
    """Return sparse video metadata. Callers must prefer parse_page transcripts over descriptions."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.").removeprefix("m.")
    path = parts.path.strip("/")
    query = parse_qs(parts.query)
    if host not in ("youtube.com", "youtu.be", "bilibili.com", "douyin.com", "iesdouyin.com",
                    "xiaohongshu.com", "kuaishou.com"):
        return {}
    parser = _Players()
    parser.feed(_decode(data, charset))
    parser.close()
    state = parser.state
    if host in ("youtube.com", "youtu.be"):
        if path == "watch":
            video_id = query.get("v", [""])[0]
        elif host == "youtu.be" or path.startswith(("shorts/", "embed/", "live/")):
            video_id = path.split("/")[-1]
        else:
            return {}
        if re.fullmatch(r"[a-zA-Z0-9_-]{11}", video_id):
            return _youtube(state, video_id)
    if host == "bilibili.com" and (m := re.fullmatch(r"video/(BV[0-9A-Za-z]+|av\d+)", path)):
        return _bilibili(state, m[1], query.get("p", ["1"])[0])
    if host in ("douyin.com", "iesdouyin.com") and (m := re.fullmatch(r"(?:share/)?video/(\d+)", path)):
        return _douyin(state, m[1])
    if host == "xiaohongshu.com" and (m := re.fullmatch(r"(?:explore|discovery/item)/([a-f0-9]+)", path)):
        note = _get(state, "__INITIAL_STATE__", "note", "noteDetailMap", m[1], "note")
        if _get(note, "type") == "video" and note.get("noteId", m[1]) == m[1]:
            streams = _rows(_get(note, "video", "media", "stream", "h264"))
            media = next((url for s in streams if s.get("audioDuration") != 0 and (url := _link(s.get("masterUrl")))), "")
            return _result(note.get("title"), note.get("desc"), media)
    if host == "kuaishou.com" and (m := re.fullmatch(r"short-video/([\w-]+)", path)):
        photo = _get(state, "__APOLLO_STATE__", "defaultClient", "VisionVideoDetailPhoto:" + m[1])
        if isinstance(photo, dict) and photo.get("id", m[1]) == m[1]:
            return _result("", photo.get("caption"), _link(photo.get("photoUrl")))
    return {}
