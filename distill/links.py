"""Two-step public link import. A preview never writes to the knowledge store."""
from __future__ import annotations

import hashlib
import re
import secrets
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from . import public_http
from .platform_video import resolve_platform
from .web_content import parse_page, parse_subtitles

MAX_MEDIA = 1024 * 1024 * 1024
MAX_TEXT = 500_000
PREVIEW_SECONDS = 15 * 60
_SHARE = re.compile(r"""https?://[^\s<>"“”‘’【】「」。，、！？；\u200b]+""", re.I)
# Preserve resource identifiers, never forward arbitrary session / tracking
# parameters or an embedded signed CDN address into evidence packets.
_RESOURCE_KEYS = {"id", "itemid", "item_id", "sku", "skuid", "sku_id", "goods_id",
                  "product_id", "v", "vid", "aid", "bvid", "p", "page", "article_id",
                  "mid", "idx", "__biz", "sn", "note_id", "post", "story_fbid"}


def _now():
    return datetime.now(timezone.utc).isoformat()


def share_url(value):
    if not isinstance(value, str) or len(value) > 16000:
        raise ValueError("请粘贴一条网页链接或分享文案")
    found = set()
    for match in _SHARE.finditer(value):
        link = match[0].rstrip(".,;!、'）】》")
        while link.endswith(")") and link.count(")") > link.count("("):
            link = link[:-1]
        found.add(link)
    if not found:
        raise ValueError("没有找到链接，请粘贴以 https:// 或 http:// 开头的公开链接")
    if len(found) > 1:
        raise ValueError("一次请解析一条链接，收录后可在资料库勾选多份资料合并蒸馏")
    return public_http.normalize_url(found.pop())


def source_url(url):
    parts = urlsplit(url)
    keep = [(k, v) for k, v in parse_qsl(parts.query) if k.lower() in _RESOURCE_KEYS
            and re.fullmatch(r"[-\w.+/=]{1,140}", v)]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(keep), ""))


def _media_suffix(head, mime, url):
    """Use container signatures, never the supplied title, to choose a file type."""
    if not mime.startswith(("audio/", "video/")) and mime != "application/octet-stream":
        return ""
    ext = Path(urlsplit(url).path).suffix.lower()
    if len(head) >= 12 and head[4:8] == b"ftyp":
        if head[8:12] in (b"avif", b"heic", b"mif1", b"heix", b"avis"):
            return ""
        if mime.startswith("audio/") or head[8:12] in (b"M4A ", b"M4B ") or ext == ".m4a":
            return ".m4a"
        return ".mov" if head[8:12] == b"qt  " else ".mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return ".webm" if b"webm" in head else ".mkv"
    if head.startswith(b"RIFF"):
        return {b"WAVE": ".wav", b"AVI ": ".avi"}.get(head[8:12], "")
    if head.startswith(b"fLaC"):
        return ".flac"
    if head.startswith((b"\xff\xf1", b"\xff\xf9")):
        return ".aac"
    if head.startswith((b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"\xff\xfa")):
        return ".mp3"
    return ""


def _media_kind(ext):
    return "audio" if ext in {".mp3", ".m4a", ".wav", ".flac", ".aac"} else "video"


def _fallback(url, message):
    return dict(kind="article", title="", text="", method="manual", url=source_url(url),
                warnings=[message], sha256="")


def _video_page(page, response):
    extra = resolve_platform(response.data, response.url, response.charset)
    if extra:
        if page["kind"] != "video":
            page.update(kind="video", text="", method="web_description", warnings=[])
        for key in ("media_url", "subtitle_url", "title"):
            if extra.get(key):
                page[key] = extra[key]
        if extra.get("text") and page["method"] != "web_transcript":
            page.update(text=extra["text"], method=extra["method"], warnings=extra["warnings"])
    if page["kind"] != "video":
        return
    if page["method"] == "web_description" and not re.search(r"\w", page["text"]):
        page["text"] = ""
    if page.get("subtitle_url") and page["method"] != "web_transcript":
        try:
            sub = public_http.fetch(page["subtitle_url"], limit=3*1024*1024, timeout=12)
            text = parse_subtitles(sub.data, sub.charset)
            if not text:
                raise ValueError
            page.update(method="web_subtitles", text=text, warnings=[],
                        sha256=hashlib.sha256(sub.data).hexdigest())
        except ValueError:
            page["warnings"].append("未能读取有效字幕，可补充转写或导入音视频文件。")
    if page.get("media_url"):
        try:
            media = public_http.normalize_url(page["media_url"])
            path = urlsplit(media).path.lower()
            if (path.endswith((".m3u8", ".mpd", ".m4s", ".html", ".htm", ".swf"))
                    or "/embed/" in path or media == response.url):
                raise ValueError
            page["media_url"] = media
        except ValueError:
            page.pop("media_url", None)
            page["warnings"].append("播放器未提供可直接收录的音视频文件。")
    if page["method"] in ("web_transcript", "web_subtitles"):
        page["warnings"].append("请核对转写内容和说话人。文字证据不包含画面分析。")
    elif not page["text"] and page.get("media_url"):
        page["warnings"] = ["页面未提供可用字幕，可下载到本机提取文字。"]
    elif not page["text"]:
        page["warnings"] = ["未获得视频内容，请补充转写或通过「选择文件」导入原件。"]


def _read(url):
    try:
        response = public_http.fetch(url, probe=True)
    except public_http.BlockedAddress:
        raise
    except ValueError as exc:
        return _fallback(url, str(exc))
    final = response.url
    mime = response.content_type
    ext = _media_suffix(response.data, mime, final)
    filename = unquote(urlsplit(final).path.rsplit("/", 1)[-1], errors="replace")
    if ext:
        if (response.length or 0) > MAX_MEDIA:
            return _fallback(url, "音视频超过 1 GiB，请下载后通过「选择文件」导入，或补充转写。")
        return dict(kind=_media_kind(ext), title=filename or "音视频", text="", method="web_media",
                    media_url=final, url=source_url(url), length=response.length, sha256="",
                    warnings=["确认收录后才会下载到本机并提取文字，识别结果需核对。"])
    try:
        if mime in {"text/vtt", "application/x-subrip"} or filename.lower().endswith((".vtt", ".srt")):
            page = dict(kind="video", title=filename, method="web_subtitles",
                        text=parse_subtitles(response.data, response.charset), warnings=[])
            if not page["text"]:
                return _fallback(url, "没有识别到有效字幕，请补充原文。")
        elif mime in {"text/html", "application/xhtml+xml", "text/plain"}:
            page = parse_page(response.data, final, mime, response.charset)
            if mime != "text/plain":
                _video_page(page, response)
        else:
            return _fallback(url, "没有识别到网页正文或支持的音视频，请上传文件或补充文字。")
    except (ValueError, RecursionError, AssertionError):
        return _fallback(url, "页面结构或编码无法解析，请补充原文或上传文件。")
    page.setdefault("sha256", hashlib.sha256(response.data).hexdigest())
    page["url"] = source_url(final if page["text"] or page.get("media_url") else url)
    return page


def _clean(value):
    # Remote JSON can contain unpaired surrogate escapes and NULs.
    return value.encode("utf-8", "replace").decode().replace("\x00", "").strip()


class LinkImports:
    """Server-issued, single-use previews. URLs for downloading stay in memory."""
    def __init__(self):
        self._previews = {}
        self._lock = threading.Lock()
        self._downloads = threading.BoundedSemaphore(2)

    def _prune(self):
        now = time.monotonic()
        for key, (expires, _) in list(self._previews.items()):
            if expires <= now:
                del self._previews[key]

    def preview(self, value):
        page = _read(share_url(value))
        page["title"] = " ".join(_clean(page["title"]).split())[:200] or urlsplit(page["url"]).hostname
        text = _clean(page["text"]).replace("\r\n", "\n").replace("\r", "\n")
        if len(text) > MAX_TEXT:
            page["warnings"].append("正文超过 50 万字，仅预览前 50 万字。完整资料请通过文件导入。")
        page["text"] = text[:MAX_TEXT].strip()
        if not page["text"] and not page.get("media_url"):
            page["method"] = "manual"
        page["has_media"] = bool(page.get("media_url"))
        page["fetched_at"] = _now()
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._prune()
            if len(self._previews) >= 16:
                del self._previews[next(iter(self._previews))]
            self._previews[token] = (time.monotonic() + PREVIEW_SECONDS, page)
        return dict(token=token, **{k: page[k] for k in (
            "title", "url", "kind", "method", "text", "warnings", "has_media", "length", "fetched_at"
        ) if k in page})

    def save(self, store, jobs, data):
        token = data.get("token")
        if not isinstance(token, str):
            raise ValueError("请先解析链接")
        with self._lock:
            self._prune()
            entry = self._previews.pop(token, None)
        if not entry:
            raise ValueError("预览已失效或已收录，请重新解析链接")
        _, page = entry
        try:
            title = data.get("title", page["title"])
            if not isinstance(title, str) or not _clean(title) or len(title) > 200:
                raise ValueError("请填写 200 字以内的资料名称")
            title = _clean(title)
            origin = {k: page[k] for k in ("url", "kind", "method", "fetched_at", "sha256")}
            mode = data.get("mode", "text")
            if mode == "media" and page["has_media"]:
                result = self._download(store, page["media_url"], title, origin)
            elif mode == "text":
                text = data.get("text", page["text"])
                if not isinstance(text, str) or not _clean(text) or len(text) > MAX_TEXT:
                    raise ValueError("请补充有效原文或转写，最多 50 万字")
                text = _clean(text)
                if text != page["text"]:
                    origin["method"] = "manual"
                result = store.import_text(title, text, origin=origin)
                # Dedupe can return a source with later, manually edited versions.
                # The immediate task should pin the text the user just reviewed.
                digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
                result["preview_version_id"] = next(
                    (v["id"] for v in result["versions"] if v["text_hash"] == digest), None)
            else:
                raise ValueError("没有可用的音视频直链，请补充文字或上传文件")
        except Exception:
            with self._lock:
                if len(self._previews) < 16:
                    self._previews[token] = entry
            raise
        if result["kind"] == "media" and result["status"] == "WAITING_INPUT":
            jobs.start(result["id"])
        return result

    def _download(self, store, url, title, origin):
        if not self._downloads.acquire(blocking=False):
            raise ValueError("正在下载其他资料，请稍后再试")
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "source"
                response = public_http.fetch(url, limit=MAX_MEDIA, timeout=180, dest=path)
                with path.open("rb") as f:
                    ext = _media_suffix(f.read(512), response.content_type, response.url)
                    if not ext:
                        raise ValueError("链接未返回可用的音视频文件，请补充文字或上传本地文件")
                    f.seek(0)
                    sha = hashlib.sha256()
                    for chunk in iter(lambda: f.read(1024 * 1024), b""):
                        sha.update(chunk)
                origin.update(kind=_media_kind(ext), method="web_media", sha256=sha.hexdigest(), fetched_at=_now())
                return store.import_file(path.rename(path.with_suffix(ext)), title=title, origin=origin)
        finally:
            self._downloads.release()
