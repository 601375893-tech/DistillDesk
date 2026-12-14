import gzip
import io
import socket
import tempfile
import unittest
import zlib
from email.message import Message
from pathlib import Path
from unittest.mock import MagicMock, patch

from distill import public_http as http

_HTTP_CONNECTION = http.http.client.HTTPConnection


def answer(ip):
    return (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))


def reply(body=b"", status=200, **fields):
    response = MagicMock(status=status)
    response.__enter__.return_value = response
    response.headers = Message()
    for key, value in fields.items():
        response.headers[key.replace("_", "-")] = value
    response.getheader = response.headers.get
    response.read1 = io.BytesIO(body).read1
    return response


class PublicHTTPTest(unittest.TestCase):
    def setUp(self):
        self.dns = self.mock("distill.public_http.socket.getaddrinfo")
        self.dns.return_value = [answer("93.184.216.34")]
        self.sock = self.mock("distill.public_http.socket.socket").return_value
        self.ssl = self.mock("distill.public_http.ssl.create_default_context").return_value
        self.conn = self.mock("distill.public_http.http.client.HTTPConnection").return_value

    def mock(self, name):
        stub = patch(name)
        self.addCleanup(stub.stop)
        return stub.start()

    def test_normalize(self):
        self.assertEqual(http.normalize_url("https://例子.中国:443/页 1?a=中&v=%20#top"),
                         "https://xn--fsqu00a.xn--fiqs8s/%E9%A1%B5%201?a=%E4%B8%AD&v=%20")
        for url in ("file:///tmp", "http://localhost", "http://x.local", "http://127.1",
                    "http://0x7f.1", "http://example.org:8080", "https://me@example.org",
                    "http://%31.example.org", "http://[::1]", "https://[::ffff:8.8.8.8]",
                    "http://[2002:7f00:1::]", "http://[64:ff9b::7f00:1]", "http://224.0.0.1",
                    "http://10.1.2.3", "http://example.org/\n", "http://example.org/%250A"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                http.normalize_url(url)
        self.dns.assert_not_called()

    def test_mixed_dns(self):
        self.dns.return_value.append(answer("169.254.169.254"))
        with self.assertRaises(ValueError):
            http.validate_public("https://example.org")
        with self.assertRaises(ValueError):
            http.fetch("https://example.org")
        self.sock.connect.assert_not_called()

    def test_synthetic_dns_requires_a_mac_tunnel_https_and_a_hostname(self):
        self.dns.return_value = [answer("198.18.1.25")]
        with patch.object(http.sys, "platform", "darwin"), patch.object(http.subprocess, "run") as route:
            route.return_value.stdout = b" interface: en0\n"
            with self.assertRaises(http.BlockedAddress):
                http.validate_public("https://example.org/")
            route.return_value.stdout = b" interface: utun4\n"
            self.assertEqual(http.validate_public("https://example.org/"), "https://example.org/")
            for url in ("http://example.org/", "https://198.18.1.25/"):
                with self.assertRaises(http.BlockedAddress):
                    http.validate_public(url)
            self.dns.return_value.append(answer("192.168.1.2"))
            with self.assertRaises(http.BlockedAddress):
                http.validate_public("https://example.org/")

    def test_pin_tls_name_and_headers(self):
        self.conn.getresponse.return_value = reply(b"abc", Content_Type="TEXT/HTML; charset=UTF-8",
                                                   Content_Length="3", Set_Cookie="session=hidden")
        r = http.fetch("https://example.org/x?q=1#demo", probe=True)
        self.assertEqual((r.data, r.length, r.size, r.charset, r.content_type),
                         (b"abc", 3, 3, "utf-8", "text/html"))
        self.dns.assert_called_once()
        self.sock.connect.assert_called_once_with(("93.184.216.34", 443))
        self.ssl.wrap_socket.assert_called_once_with(self.sock, server_hostname="example.org")
        self.assertEqual(self.conn.request.call_args.args, ("GET", "/x?q=1"))
        self.assertNotIn("Cookie", self.conn.request.call_args.kwargs["headers"])
        self.assertNotIn("set-cookie", r.headers)

    def test_redirect_rechecks_same_domain(self):
        self.dns.side_effect = [[answer("93.184.216.34")], [answer("127.0.0.1")]]
        self.conn.getresponse.return_value = reply(status=302, Location="/other")
        with self.assertRaises(ValueError):
            http.fetch("https://example.org/path")
        self.sock.connect.assert_called_once()

    def test_redirect_limit_and_private_errors(self):
        self.conn.getresponse.return_value = reply(status=301, Location="/other?token=secret")
        with self.assertRaises(ValueError) as err:
            http.fetch("https://example.org/path?token=secret")
        self.assertNotIn("secret", str(err.exception))
        self.assertEqual(self.conn.request.call_count, 6)

    def test_forbidden_redirect(self):
        for location in ("file:///tmp", "http://127.0.0.1", "http://[secret]/?token=abc"):
            self.conn.getresponse.return_value = reply(status=302, Location=location)
            with self.assertRaises(ValueError) as err:
                http.fetch("https://example.org")
            self.assertNotIn("secret", str(err.exception))
        self.assertEqual(self.conn.request.call_count, 3)

    def test_standard_library_chunked_read_on_simulated_socket(self):
        self.sock.makefile.return_value = io.BytesIO(
            b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n0\r\n\r\n")
        with patch("distill.public_http.http.client.HTTPConnection", _HTTP_CONNECTION):
            result = http.fetch("http://example.org/page")
        self.assertEqual(result.data, b"abc")
        self.assertIn(b"Host: example.org\r\n", self.sock.sendall.call_args.args[0])
        self.dns.assert_called_once()

    def test_probe_and_redirect(self):
        for mime in ("video/mp4", "audio/mpeg", "application/octet-stream"):
            self.conn.getresponse.side_effect = [
                reply(status=302, Location="/a.mp4?t=1"),
                reply(b"A"*4096, Content_Type=mime, Content_Length="4096")]
            r = http.fetch("http://example.org", probe=True, limit=1024)
            self.assertEqual((r.url, r.size, r.length), ("http://example.org/a.mp4?t=1", 512, 4096))
        self.conn.getresponse.side_effect = [reply(b"A"*2048, Content_Type="text/html")]
        self.assertEqual(http.fetch("http://example.org/a.mp4", probe=True).size, 2048)

    def test_decodes_bounded_web_and_subtitle_responses(self):
        source = "测试文本".encode() * 100
        for mime, encoding, packed in (("text/html", "GZip", gzip.compress(source)),
                                       ("text/vtt", "deflate", zlib.compress(source)),
                                       ("application/json", "gzip", gzip.compress(source))):
            self.conn.getresponse.return_value = reply(packed, Content_Type=mime, Content_Encoding=encoding,
                                                       Content_Length=str(len(packed)))
            result = http.fetch("https://example.org", limit=len(source), probe=True)
            self.assertEqual(result.data, source)
            self.assertEqual((result.size, result.length), (len(packed), len(packed)))

    def test_rejects_invalid_and_oversized_compression(self):
        for encoding, compress in (("gzip", gzip.compress), ("deflate", zlib.compress)):
            valid = compress(b"123")
            for body, limit in ((valid[:-1], 100), (valid + valid, 100), (b"bad", 100),
                                (compress(b"a" * 10000), 100), (valid, len(valid) - 1)):
                with self.subTest(encoding=encoding, limit=limit), self.assertRaises(ValueError):
                    self.conn.getresponse.return_value = reply(body, Content_Type="text/html",
                                                               Content_Encoding=encoding)
                    http.fetch("https://example.org", limit=limit)

    def test_rejects_compressed_media_and_streaming_downloads(self):
        for mime in ("video/mp4", "audio/mpeg", "application/octet-stream"):
            self.conn.getresponse.return_value = reply(gzip.compress(b"abc"), Content_Type=mime,
                                                       Content_Encoding="gzip")
            with self.assertRaises(ValueError):
                http.fetch("https://example.org/movie.mp4", probe=True)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "test"
            self.conn.getresponse.return_value = reply(gzip.compress(b"abc"), Content_Type="text/html",
                                                       Content_Encoding="gzip")
            with self.assertRaises(ValueError):
                http.fetch("https://example.org", dest=target)
            self.assertFalse(target.exists())

    def test_destination_and_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "test"
            for args in ({"Content_Length": "8"}, {"Content_Encoding": "gzip"}, {},
                         {"Content_Length": "4", "Transfer_Encoding": "chunked"}):
                self.conn.getresponse.return_value = reply(b"12345", **args)
                with self.assertRaises(ValueError):
                    http.fetch("https://example.org", limit=4, dest=target)
                self.assertFalse(target.exists())
            self.conn.getresponse.return_value = reply(b"123", Content_Length="4")
            with self.assertRaises(ValueError):
                http.fetch("https://example.org", dest=target)
            self.assertFalse(target.exists())
            self.conn.getresponse.return_value = reply(b"data")
            r = http.fetch("https://example.org", dest=target, limit=4)
            self.assertEqual((r.size, r.data, target.read_bytes()), (4, b"", b"data"))
            with self.assertRaises(ValueError):
                http.fetch("https://example.org", dest=target)
            self.assertEqual(target.read_bytes(), b"data")

    def test_timeout(self):
        with self.assertRaises(ValueError):
            http.fetch("https://example.org", timeout=0)
        self.sock.connect.assert_not_called()
