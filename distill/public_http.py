"""Bounded, anonymous HTTP reads for public link imports."""

import http.client
import ipaddress
import queue
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urljoin, urlsplit, urlunsplit


@dataclass(frozen=True)
class Response:
    url: str
    content_type: str
    charset: Optional[str]
    data: bytes
    size: int
    length: Optional[int]
    headers: dict


_PORTS = {"http": 80, "https": 443}
_MEDIA = re.compile(r"\.(mp4|m4v|mov|mkv|avi|webm|flv|mpg|mpeg|3gp|ogg|mp3|wav|aac|flac|m4a|opus|weba|oga)$", re.I)
_UNSAFE = re.compile(r"[\x00-\x1f\x7f-\x9f\\]|%(?![a-f\d]{2})|%(?:25)*(?:0[\da-f]|1[\da-f]|7f|5c)", re.I)
_DNS_SLOTS = threading.BoundedSemaphore(8)
_TUN_RANGE = ipaddress.ip_network("198.18.0.0/15")


class BlockedAddress(ValueError):
    """A blocked destination must never be used as a source link."""


def _tunnel_route(ip):
    # Some macOS DNS proxies synthesize 198.18/15 answers on a utun interface.
    # Never make an exception for a literal IP, a LAN route or plaintext HTTP.
    if sys.platform != "darwin" or ip not in _TUN_RANGE:
        return False
    try:
        result = subprocess.run(["/sbin/route", "-n", "get", str(ip)],
                                capture_output=True, timeout=1, check=True)
        return bool(re.search(rb"(?m)^\s*interface:\s*utun\d+\s*$", result.stdout))
    except (OSError, subprocess.SubprocessError):
        return False


def _public_ip(address):
    ip = ipaddress.ip_address(address)
    if (not ip.is_global or ip.is_multicast or ip.is_reserved
            or (ip.version == 4 and ip in ipaddress.ip_network("192.0.0.0/24"))
            or (ip.version == 6 and (
                ip not in ipaddress.ip_network("2000::/3")
                or ip in ipaddress.ip_network("2001::/23")
                or ip in ipaddress.ip_network("2002::/16")
                or ip in ipaddress.ip_network("3fff::/20")))):
        raise BlockedAddress("仅支持可公开访问的互联网地址")
    return ip


def _check_raw(value):
    if (not isinstance(value, str) or not value or len(value) > 8192
            or value != value.strip() or _UNSAFE.search(value)):
        raise ValueError("请粘贴有效的公开网页链接")


def normalize_url(value: str) -> str:
    _check_raw(value)
    try:
        parts = urlsplit(value)
        port = _PORTS.get(parts.scheme)
        if (not port or not parts.hostname or parts.port not in (None, port)
                or any(c in parts.netloc for c in "@%") or parts.netloc.endswith(":")):
            raise ValueError
        host = parts.hostname.encode("idna").decode("ascii").lower().removesuffix(".")
        if ":" in host:
            if parts.netloc.lower() not in ("[" + host + "]", f"[{host}]:{port}"):
                raise ValueError
            host = f"[{_public_ip(host)}]"
        else:
            labels = host.split(".")
            if (len(host) > 253 or len(labels) < 2 or "[" in parts.netloc
                    or labels[-1] in {"localhost", "local", "internal", "lan", "home", "arpa", "onion"}
                    or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)):
                raise ValueError
            # Reject abbreviated, octal and hexadecimal address spellings.
            if re.fullmatch(r"(?:0x[a-f0-9]+|[0-9]+)", labels[-1]):
                _public_ip(host)
        safe = "/:@!$&'()*+,;=%"
        return urlunsplit((parts.scheme, host, quote(parts.path or "/", safe=safe),
                           quote(parts.query, safe=safe + "?"), ""))
    except (ValueError, UnicodeError):
        raise BlockedAddress("仅支持公开的 HTTP 或 HTTPS 链接，请检查域名和端口") from None


def _remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise ValueError("读取链接超时，请稍后重试")
    return seconds


def _resolve(host, port, deadline):
    # getaddrinfo has no timeout. Bound both waiting and outstanding lookups.
    _remaining(deadline)
    results = queue.Queue()

    def lookup():
        try:
            results.put(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        except (OSError, ValueError):
            results.put([])
        finally:
            _DNS_SLOTS.release()

    if not _DNS_SLOTS.acquire(blocking=False):
        raise ValueError("域名解析繁忙，请稍后重试")
    try:
        threading.Thread(target=lookup, daemon=True).start()
    except RuntimeError:
        _DNS_SLOTS.release()
        raise ValueError("域名解析繁忙，请稍后重试") from None
    try:
        answers = results.get(timeout=_remaining(deadline))
    except queue.Empty:
        raise ValueError("域名解析超时，请稍后重试") from None
    if not answers:
        raise ValueError("无法解析链接域名，请检查网络或链接")
    addresses = []
    for family, _, _, _, addr in answers:
        ip = ipaddress.ip_address(addr[0])
        if not (port == 443 and host[-1].isalpha() and _tunnel_route(ip)):
            _public_ip(addr[0])
        if family not in (socket.AF_INET, socket.AF_INET6):
            raise ValueError("不支持该网络地址")
        addresses.append((family, (str(ip), port)))
    return addresses


def validate_public(url: str) -> str:
    url = normalize_url(url)
    parts = urlsplit(url)
    _resolve(parts.hostname, _PORTS[parts.scheme], time.monotonic() + 20)
    return url


def _connect(parts, deadline):
    port = _PORTS[parts.scheme]
    host = parts.hostname
    for family, address in _resolve(host, port, deadline):
        # Connect to the exact validated IP. Retain the DNS name for SNI and Host.
        try:
            sock = socket.socket(family, socket.SOCK_STREAM)
        except OSError:
            continue
        try:
            sock.settimeout(_remaining(deadline))
            sock.connect(address)
            if parts.scheme == "https":
                sock.settimeout(_remaining(deadline))
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            conn = http.client.HTTPConnection(host, port, timeout=_remaining(deadline))
            conn.auto_open = 0  # Never fall back to the client's unpinned resolver.
            conn.sock = sock
            return conn
        except OSError:
            sock.close()
        except Exception:
            sock.close()
            raise
    raise ValueError("无法连接公开网站，请检查网络或证书")


def _decode_body(data, encoding, limit):
    # Both gzip and HTTP deflate have a checksum. Require a complete single
    # stream, without an unbounded flush or a second concatenated member.
    decoder = zlib.decompressobj(zlib.MAX_WBITS + (16 if encoding == "gzip" else 0))
    try:
        body = decoder.decompress(data, limit + 1)
    except zlib.error:
        raise ValueError("网页压缩数据损坏，请改为粘贴原文") from None
    if len(body) > limit or decoder.unconsumed_tail:
        raise ValueError("链接解压后内容过大，请下载后通过文件导入")
    if not decoder.eof or decoder.unused_data:
        raise ValueError("网页压缩数据不完整或格式异常")
    return body


def _read(response, url, deadline, limit, dest, probe):
    msg = response.headers
    encoding = ",".join(msg.get_all("Content-Encoding", ["identity"])).strip().lower()
    transfer = msg.get_all("Transfer-Encoding", [])
    lengths = msg.get_all("Content-Length", [])
    if ((transfer and [v.lower() for v in transfer] != ["chunked"])
            or (transfer and lengths) or len(lengths) > 1
            or (lengths and not re.fullmatch(r"[0-9]{1,20}", lengths[0]))):
        raise ValueError("网站返回的内容长度或传输格式异常")
    length = int(lengths[0]) if lengths else None
    mime = msg.get_content_type() if msg.get("Content-Type") else "application/octet-stream"
    if encoding != "identity":
        text_types = {"text/html", "text/plain", "text/vtt", "text/xml", "text/json",
                      "application/json", "application/xml", "application/xhtml+xml",
                      "application/x-subrip", "application/ttml+xml"}
        if dest is not None or mime not in text_types or encoding not in {"gzip", "deflate"}:
            raise ValueError("网站返回不支持的压缩内容，请改为粘贴原文或上传文件")
    charset = msg.get_content_charset()
    headers = {"content-type": mime}
    if length is not None:
        headers["content-length"] = str(length)
    sample = probe and (mime.startswith(("audio/", "video/")) or
                        (mime == "application/octet-stream" and _MEDIA.search(urlsplit(url).path)))
    if not sample and length is not None and length > limit:
        raise ValueError("链接内容过大，请下载后通过文件导入")
    cap = min(512, limit) if sample else limit + 1
    data = bytearray()
    size = 0
    output = Path(dest).open("xb") if dest is not None else None
    try:
        try:
            while size < cap:
                chunk = response.read1(min(65536, cap - size))
                _remaining(deadline)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise ValueError("链接内容过大，请下载后通过文件导入")
                if output is not None:
                    output.write(chunk)
                else:
                    data.extend(chunk)
            if length is not None and size != min(length, cap):
                raise ValueError("链接内容不完整，请稍后重试")
        finally:
            if output is not None:
                output.close()
    except Exception:
        if output is not None:
            Path(dest).unlink(missing_ok=True)
        raise
    # size and length retain wire byte counts even when the returned data is decoded.
    if encoding == "identity":
        body = bytes(data)
    else:
        body = _decode_body(data, encoding, limit)
        _remaining(deadline)
    return Response(url, mime, charset, body, size, length, headers)


def fetch(url, *, limit=5 * 1024 * 1024, timeout=20, dest=None, probe=False):
    """Fetch anonymously. dest receives the body instead of data; probe samples media."""
    if not isinstance(limit, int) or limit <= 0:
        raise ValueError("读取大小限制必须为正整数")
    deadline = time.monotonic() + timeout
    url = normalize_url(url)
    for _ in range(6):
        parts = urlsplit(url)
        try:
            conn = _connect(parts, deadline)
            sock = conn.sock

            def abort(sock=sock):
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            timer = threading.Timer(max(0, deadline - time.monotonic()), abort)
            timer.daemon = True
            timer.start()
            try:
                target = urlunsplit(("", "", parts.path, parts.query, ""))
                conn.request("GET", target, headers={"Host": parts.netloc, "Accept-Encoding": "identity",
                                                     "Connection": "close", "User-Agent": "Distill/1.0"})
                with conn.getresponse() as response:
                    _remaining(deadline)
                    if response.status in (301, 302, 303, 307, 308):
                        location = response.getheader("Location")
                        _check_raw(location)
                        try:
                            url = normalize_url(urljoin(url, location))
                        except ValueError:
                            raise BlockedAddress("网站跳转到了无效或非公开地址") from None
                        continue
                    if response.status != 200:
                        raise ValueError(f"网页读取失败（HTTP {response.status}），请改为粘贴原文或上传文件")
                    return _read(response, url, deadline, limit, dest, probe)
            finally:
                timer.cancel()
                conn.close()
        except (OSError, http.client.HTTPException, UnicodeError):
            raise ValueError("读取链接失败，请检查网络或改为上传文件") from None
    raise ValueError("网页跳转次数过多，请粘贴最终链接")
