"""Extract public page evidence without a browser, script execution or network I/O."""
from __future__ import annotations

import html
import json
import math
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit


def _decode(data, charset):
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig", "replace")
    match = re.search(rb"""charset\s*=\s*["']?([\w.-]+)""", data[:4096], re.I)
    declared = charset or (match[1].decode() if match else "")
    names = {"gbk": "gb18030", "gb2312": "gb18030", "gb18030": "gb18030",
             "big5": "big5", "shift_jis": "shift_jis", "windows-1252": "cp1252"}
    for name in ("utf-8", names.get(declared.lower(), "gb18030")):
        try:
            return data.decode(name)
        except UnicodeDecodeError:
            pass
    raise ValueError("网页或字幕编码无法识别，请粘贴原文。")


def _clean(value):
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return ""
    text = str(value).replace("\u200b", "").replace("\x00", "")
    return " ".join(re.sub(r"[\ud800-\udfff]", "\ufffd", text).split())


def _absolute(base, link):
    if isinstance(link, str) and link.strip() and len(link) <= 8192:
        try:
            target = urljoin(base, link.strip())
            if urlsplit(target).scheme in {"http", "https"}:
                return target
        except ValueError:
            pass
    return ""


def _entities(value, depth=0):
    """Only inspect primary schema.org nodes, never arbitrary script state."""
    if depth > 6:
        return
    if isinstance(value, list):
        for item in value[:64]:
            yield from _entities(item, depth + 1)
    elif isinstance(value, dict):
        for key in ("mainEntity", "@graph"):
            if key in value:
                yield from _entities(value[key], depth + 1)
        if "@type" in value:
            yield value


_VOID = set("area base br col embed hr img input link meta param source track wbr".split())
_IGNORE = set("nav footer aside form button select script style svg template noscript iframe textarea".split())
_BLOCK = set("p div section article main br hr blockquote li h1 h2 h3 h4 h5 tr dt dd pre".split())
_NOISE = re.compile(r"(?:^|[\s_-])(nav|menu|footer|sidebar|cookie|comments?|recommend|share|ads?|login)(?:$|[\s_-])")
_WALL = re.compile(r"请先登录|登录后(?:查看|可见|继续|阅读)|访问验证|安全验证|完成验证后|访问过于频繁|"
                   r"环境异常|请开启JavaScript|扫码登录|^登录$|^login$|"
                   r"enable javascript|sign in to continue|just a moment\.\.\.|access denied|verify you are human", re.I)


class _Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.meta = {}
        self.entities = {}
        self.links = {}
        self.parts = {key: [] for key in ("body", "main", "article", "title", "h1", "ld")}
        self.channel = "body"
        self.in_video = False
        self.product_page = False

    def read_html(self, raw):
        try:
            self.feed(raw)
            self.close()
        except AssertionError as exc:
            raise ValueError("网页标记无法解析，请粘贴原文。") from exc

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        marker = f"{a.get('id', '')} {a.get('class', '')}".lower()
        previous = self.channel
        if tag not in _VOID:
            if len(self.stack) >= 512:
                raise ValueError("网页结构嵌套过深，请粘贴原文。")
            self.stack.append((tag, previous, self.in_video))
        if previous is None:
            return
        if tag == "meta":
            key = a.get("property") or a.get("name") or a.get("itemprop")
            if key and a.get("content"):
                self.meta.setdefault(key.lower(), _clean(a["content"][:16384]))
            return
        if tag == "script" and (a.get("type") or "").lower().split(";")[0].strip() == "application/ld+json":
            self.parts["ld"].clear()
            self.channel = "ld"
            return
        if tag in _IGNORE or "hidden" in a or a.get("aria-hidden") == "true" or _NOISE.search(marker) or (
                a.get("id") != "js_content" and re.search(
                    r"display\s*:\s*none|visibility\s*:\s*hidden", a.get("style") or "", re.I)):
            if tag not in _VOID:
                self.channel = None
            return
        if ({"product_page", "product-page", "product-detail", "product_detail", "product_main"}
                .intersection(marker.split()) or
                (a.get("itemtype") or "").rstrip("/").lower().endswith("schema.org/product")):
            self.product_page = True
        if tag == "video":
            self.in_video = True
        if self.in_video and a.get("src"):
            if tag in ("video", "source"):
                self.links.setdefault("media", a["src"])
            if tag == "track" and (a.get("kind") or "subtitles").lower() in ("subtitles", "captions"):
                self.links.setdefault("subtitle", a["src"])
        if tag in _BLOCK:
            self.handle_data("\n")
        if tag in ("title", "h1"):
            self.channel = tag
        elif tag == "article" or {"js_content", "rich_media_content", "article-content", "post-content",
                                  "article-body", "entry-content"}.intersection(marker.split()):
            self.channel = "article"
        elif tag == "main" and previous == "body":
            self.channel = "main"

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                if self.channel == "ld":
                    self._read_schema()
                _, self.channel, self.in_video = self.stack[i]
                del self.stack[i:]
                if tag in _BLOCK:
                    self.handle_data("\n")
                elif tag in ("th", "td"):
                    self.handle_data(" ")
                break

    def handle_data(self, data):
        if self.channel is not None:
            self.parts[self.channel].append(data)

    def _read_schema(self):
        raw = "".join(self.parts["ld"])
        if len(raw) > 1_000_000:
            return
        try:
            root = json.loads(raw)
            for node in _entities(root):
                types = node["@type"]
                for name in types if isinstance(types, list) else [types]:
                    if isinstance(name, str):
                        self.entities.setdefault(name.rsplit("/", 1)[-1].lower(), node)
        except (ValueError, RecursionError):
            pass

    def body(self, key):
        lines = (_clean(line) for line in "".join(self.parts[key]).splitlines())
        return "\n".join(line for line in lines if line and line not in
                         {"登录", "注册", "立即登录", "分享", "首页", "返回顶部", "阅读全文", "关注", "点赞"})


def _rich_text(value):
    text = html.unescape(_clean(value))
    if re.search(r"<[A-Za-z]", text):
        page = _Page()
        page.read_html(text)
        return page.body("article") or page.body("main") or page.body("body")
    return text


def _product(node, meta, body):
    fields = []
    brand = node.get("brand")
    if isinstance(brand, dict):
        brand = brand.get("name")
    for key, value in (("品牌", brand or meta.get("product:brand")), ("型号", node.get("model")),
                       ("SKU", node.get("sku") or meta.get("product:retailer_item_id")),
                       ("商品描述", _rich_text(node.get("description") or meta.get("og:description") or meta.get("description")))):
        if _clean(value):
            fields.append(f"{key}：{_clean(value)}")
    offers = node.get("offers") or {}
    for offer in (offers if isinstance(offers, list) else [offers])[:20]:
        if not isinstance(offer, dict):
            continue
        currency = _clean(offer.get("priceCurrency") or meta.get("product:price:currency") or meta.get("pricecurrency"))
        for label, price in (("标价", offer.get("price", meta.get("product:price:amount") or meta.get("price"))),
                             ("最低价", offer.get("lowPrice")), ("最高价", offer.get("highPrice")),
                             ("促销价", meta.get("product:sale_price:amount")), ("价格有效期至", offer.get("priceValidUntil"))):
            if _clean(price):
                unit = "" if label.endswith("至") else currency.upper()
                fields.append(f"{label}：{_clean(price)} {unit}".strip())
    if body:
        fields.append(body)
    return "\n".join(dict.fromkeys(fields))


def parse_page(data: bytes, url: str, content_type: str = "text/html", charset=None) -> dict:
    raw = _decode(data, charset)
    page = _Page()
    if content_type.startswith("text/plain"):
        page.handle_data(raw)
    else:
        page.read_html(raw)
    meta, nodes = page.meta, page.entities
    og = meta.get("og:type", "").lower()
    article = nodes.get("article") or nodes.get("newsarticle") or nodes.get("blogposting") or {}
    product = nodes.get("product") or {}
    video = nodes.get("videoobject") or {}
    kind = "article"
    if (product or "product" in og or "product:price:amount" in meta
            or ("price" in meta and "pricecurrency" in meta)
            or (page.product_page and not article and "article" not in og)):
        kind = "product"
    elif "article" not in og and not article and ("video" in og or
            (not page.body("article") and (video or page.links or "og:video" in meta or "og:video:url" in meta))):
        kind = "video"
    node = {"product": product, "article": article, "video": video}[kind]
    title = (meta.get("og:title") or _clean(node.get("headline")) or _clean(node.get("name"))
             or _clean(page.body("h1")) or _clean(page.body("title")) or meta.get("twitter:title", ""))
    body = page.body("article") or page.body("main") or page.body("body")
    if body == title:
        body = ""
    warnings = []
    result = dict(kind=kind, title=title[:300], warnings=warnings)
    if kind == "product":
        method = "web_product"
        text = _product(product, meta, body)
        warnings.append("商品价格和促销为页面快照，规格、库存及实际成交价需核对。")
    elif kind == "video":
        text = _rich_text(video.get("transcript"))
        method = "web_transcript" if text else "web_description"
        if not text:
            text = _rich_text(video.get("description") or meta.get("og:description")
                              or meta.get("twitter:description") or meta.get("description"))
            warnings.append("仅提取视频页面简介，未获取字幕、声音或画面证据。")
        media = page.links.get("media") or video.get("contentUrl")
        if not media:
            og_media = meta.get("og:video:secure_url") or meta.get("og:video:url") or meta.get("og:video", "")
            og_type = meta.get("og:video:type", "").lower()
            if og_type.startswith(("audio/", "video/")) or re.search(
                    r"\.(?:mp4|m4a|webm|mp3|mov|mkv|wav|avi|aac|flac)(?:[?#]|$)", og_media, re.I):
                media = og_media
        result.update(media_url=_absolute(url, media), subtitle_url=_absolute(url, page.links.get("subtitle")))
    else:
        method = "web_article"
        text = _rich_text(article.get("articleBody")) or body
    if _WALL.search(title) or (len(body) < 400 and _WALL.search(body)):
        text = ""
        result.pop("media_url", None)
        result.pop("subtitle_url", None)
    if not text or text == title:
        warnings.append("未取得有效正文，页面可能需要登录或动态加载。")
        text = ""
    result.update(text=text, method=method)
    return result


def _time(seconds):
    seconds = float(seconds)
    if not math.isfinite(seconds) or not 0 <= seconds < 3600000:
        raise ValueError
    minutes, ms = divmod(round(seconds * 1000), 60000)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{ms // 1000:02}.{ms % 1000:03}"


def _json_cues(raw):
    try:
        root = json.loads(raw)
    except (ValueError, RecursionError):
        return
    rows = (root.get("body") or root.get("events")) if isinstance(root, dict) else root
    if not isinstance(rows, list):
        return
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            if "tStartMs" in row:
                start = float(row["tStartMs"]) / 1000
                end = start + float(row.get("dDurationMs", 0)) / 1000
                text = "".join(seg.get("utf8", "") for seg in row["segs"] if isinstance(seg, dict))
            else:
                start = row.get("from", row.get("start"))
                end = row.get("to", row.get("end", start))
                text = _clean(row.get("content") or row.get("text"))
            yield _time(start), _time(end), text
        except (ValueError, KeyError, OverflowError, TypeError):
            continue


def _timed_cues(raw):
    timestamp = r"((?:\d{1,3}:)?[0-5]\d:[0-5]\d[.,]\d{3})"
    pattern = re.compile(r"^" + timestamp + r"\s+-->\s+" + timestamp)
    for block in re.split(r"\n[ \t]*\n", raw.replace("\r\n", "\n")):
        lines = block.strip().splitlines()
        if not lines or lines[0].startswith(("NOTE", "STYLE", "REGION")):
            continue
        for i, line in enumerate(lines[:2]):
            match = pattern.match(line)
            if match:
                start, end = (("00:" if t.count(":") == 1 else "") + t.replace(",", ".") for t in match.groups())
                yield start, end, " ".join(lines[i + 1:])
                break


def parse_subtitles(data: bytes, charset=None) -> str:
    raw = _decode(data, charset).strip()
    cues = _json_cues(raw) if raw.startswith(("{", "[")) else _timed_cues(raw)
    output = []
    previous = ""
    for start, end, text in cues:
        text = _clean(html.unescape(re.sub(r"<[^>]{1,250}>", "", text)))
        if text and text != previous:
            output.append(f"[{start} --> {end}] {text}")
            previous = text
    return "\n".join(output)
