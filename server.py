"""Loopback-only, single-user knowledge workbench. Not a public web server."""
import argparse
import base64
import binascii
import json
import os
import mimetypes
import secrets
import tempfile
from threading import Lock
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from distill import __version__, capabilities, handoff
from distill.core import Store, export_files
from distill.jobs import ExtractionJobs
from distill.links import LinkImports
from distill.uploads import UploadManager

ROOT = Path(__file__).resolve().parent
MAX_BODY = 72 * 1024 * 1024
MAX_UPLOAD_CHUNK_BODY = 6 * 1024 * 1024

class Server(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, address, data):
        if address[0] != "127.0.0.1":
            raise ValueError("DistillDesk only serves 127.0.0.1")
        if os.name != "posix":
            raise OSError("DistillDesk requires macOS or Linux. On Windows try WSL.")
        import fcntl

        # Bind before opening or updating any existing workspace. A competing
        # process must not mark a live transcription as interrupted.
        self._lock_fd = None
        super().__init__(address, Handler)
        try:
            folder = Path(data).expanduser().resolve()
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            self._lock_fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
            try:
                fcntl.flock(self._lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise OSError("Workspace in use. Stop its server or use a different --data directory.") from exc
            self.store = Store(folder)
            self.demo = (folder / ".distilldesk-demo-v1").is_file()
            self.example_lock = Lock()
            self.token = secrets.token_urlsafe(32)
            self.uploads = UploadManager(folder / "uploads")
            self.links = LinkImports()
            self.extractions = ExtractionJobs(self.store)
        except BaseException:
            self.server_close()
            raise

    def server_close(self):
        super().server_close()
        if self._lock_fd is not None:
            os.close(self._lock_fd)
            self._lock_fd = None


class Handler(BaseHTTPRequestHandler):
    server_version = f"DistillDesk/{__version__}"
    def log_message(self, format, *args):
        # Never log body, prompts, filenames or query strings.
        pass

    def send(self, status, body, content_type="application/json; charset=utf-8", download=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode() if content_type.startswith("application/json") else body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if download:
            self.send_header("Content-Disposition", 'attachment; filename="' + download + '"')
        try:
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            # A tab may have navigated away during the local media capability probe.
            self.close_connection = True

    def allowed(self, write=False):
        port = self.server.server_address[1]
        hosts = {"127.0.0.1:" + str(port), "localhost:" + str(port)}
        if self.headers.get("Host") not in hosts:
            self.send(403, {"error": "仅允许本机访问"}); return False
        origin = self.headers.get("Origin")
        if origin and origin not in {"http://" + h for h in hosts}:
            self.send(403, {"error": "不允许跨站访问"}); return False
        if write and not secrets.compare_digest(self.headers.get("X-CSRF-Token", ""), self.server.token):
            self.send(403, {"error": "页面会话失效，请刷新后重试"}); return False
        return True

    def do_GET(self):
        if not self.allowed(): return
        path = urlparse(self.path).path
        store = self.server.store
        try:
            if path == "/api/config":
                return self.send(200, {
                    "csrf": self.server.token,
                    "mode": "codex_packet",
                    "version": __version__,
                    "demo": self.server.demo,
                    "product": "distilldesk",
                    "data_dir": str(store.root),
                    "max_file_bytes": self.server.uploads.max_file_bytes,
                    "chunk_bytes": self.server.uploads.chunk_bytes,
                })
            if path == "/api/health":
                return self.send(200, {"app": "distilldesk", "status": "ok", "data_dir": str(store.root.resolve())})
            if path == "/api/capabilities":
                return self.send(200, capabilities.catalog())
            if path == "/api/extraction/capabilities":
                from distill.media import capabilities as media_capabilities
                return self.send(200, media_capabilities())
            if path == "/api/community":
                from community.field import catalog_entry
                from community.kits import catalog
                return self.send(200, [dict(catalog_entry(), real=True),
                                       *(dict(item, real=False) for item in catalog())])
            if path == "/api/community/skills":
                from community.resources import skill_pack
                return self.send(200, skill_pack(), "application/zip", "DistillDesk-Skills.zip")
            if path.startswith("/api/community/skills/"):
                from community.resources import skill_pack
                name = path.removeprefix("/api/community/skills/")
                return self.send(200, skill_pack(name), "application/zip", name + ".zip")
            if path == "/api/assets": return self.send(200, store.list_assets())
            if path == "/api/library": return self.send(200, store.library_snapshot())
            if path == "/api/task-library": return self.send(200, store.task_library_snapshot())
            if path == "/api/task-summaries": return self.send(200, store.task_summaries())
            if path == "/api/sources": return self.send(200, store.list_sources())
            if path == "/api/tasks": return self.send(200, store.list_tasks())
            parts = path.strip("/").split("/")
            if len(parts) == 4 and parts[:2] == ["api", "sources"] and parts[3] == "extraction":
                return self.send(200, self.server.extractions.latest(int(parts[2])))
            if len(parts) == 3 and parts[:2] == ["api", "sources"]:
                return self.send(200, store.get_source(int(parts[2])))
            if len(parts) >= 3 and parts[:2] == ["api", "tasks"]:
                task_id = int(parts[2])
                if len(parts) == 3: return self.send(200, store.get_task(task_id))
                if len(parts) == 4 and parts[3] == "packet":
                    return self.send(200, store.task_packet(task_id), "text/markdown; charset=utf-8", "codex-task.md")
                if len(parts) == 4 and parts[3] == "download":
                    task = store.get_task(task_id)
                    if task["status"] != "EXPORTED": raise ValueError("请先导出已批准的版本")
                    result = store.export_task(task_id)
                    name = parse_qs(urlparse(self.path).query).get("file", [""])[0]
                    allowed_files = export_files(task) + ["manifest.json"]
                    if name not in allowed_files: raise ValueError("无效产物文件")
                    directory = Path(result["path"])
                    return self.send(200, (directory / name).read_bytes(), "text/plain; charset=utf-8", Path(name).name)
            static = {
                "/": "index.html",
                "/app.js": "app.js",
                "/enterprise.js": "enterprise.js",
                "/library.js": "library.js",
                "/library.css": "library.css",
                "/links.js": "links.js",
                "/links.css": "links.css",
                "/community.js": "community.js",
                "/community.css": "community.css",
                "/studio.js": "studio.js",
                "/studio.css": "studio.css",
                "/project-result.js": "project-result.js",
                "/project-result.css": "project-result.css",
                "/distiller.css": "distiller.css",
                "/workspace.css": "workspace.css",
                "/style.css": "style.css",
                "/galaxy.css": "galaxy.css",
                "/galaxy-figma.svg": "galaxy-figma.svg",
            }
            if path in static:
                f = ROOT / "web" / static[path]
                return self.send(200, f.read_bytes(), mimetypes.guess_type(str(f))[0] + "; charset=utf-8")
            return self.send(404, {"error": "未找到"})
        except (ValueError, KeyError, FileNotFoundError) as e:
            self.send(400, {"error": str(e)})
        except Exception:
            traceback.print_exc()
            self.send(500, {"error": "读取失败，请检查本地运行日志"})

    def do_POST(self):
        if not self.allowed(write=True): return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            path = urlparse(self.path).path
            if length <= 0 or length > MAX_BODY:
                return self.send(413, {"error": "请求过大或为空；大文件请使用分块上传"})
            if ((path == "/api/links/preview" and length > 128 * 1024)
                    or (path == "/api/import/link" and length > 6 * 1024 * 1024)):
                return self.send(413, {"error": "内容过长，请分段或通过文件导入"})
            if path.startswith("/api/uploads/") and path.endswith("/chunk") and length > MAX_UPLOAD_CHUNK_BODY:
                return self.send(413, {"error": "上传分块请求过大，请刷新后重试"})
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self.send(415, {"error": "需要 JSON 格式"})
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict): raise ValueError("请求必须是对象")
            s = self.server.store
            if path == "/api/community":
                from community import kits, field
                key = data.get("id")
                if not isinstance(key, str) or not key or len(key) > 80:
                    raise ValueError("请选择一个案例")
                with self.server.example_lock:
                    module = field if key == "release-check" else kits
                    task = module.instantiate(s, key)
                result = {"id": task["id"], "status": task["status"]}
            elif path == "/api/library":
                result = s.manage_library(data)
            elif path == "/api/task-library":
                result = s.manage_task_library(data)
            elif path == "/api/uploads":
                result = self.server.uploads.create(data.get("name", ""), data.get("size", ""))
            elif path.startswith("/api/uploads/"):
                parts = path.strip("/").split("/")
                if len(parts) != 4:
                    return self.send(404, {"error": "未找到"})
                _, category, upload_id, action = parts
                if category != "uploads":
                    return self.send(404, {"error": "未找到"})
                if action == "chunk":
                    result = self.server.uploads.append_chunk(upload_id, data.get("offset", ""), data.get("content", ""))
                elif action == "complete":
                    upload_path = self.server.uploads.complete(upload_id)
                    try:
                        result = s.import_file(upload_path)
                        if result['kind'] == 'media' and result['status'] == 'WAITING_INPUT':
                            self.server.extractions.start(result['id'])
                    finally:
                        self.server.uploads.finish_cleanup(upload_id)
                elif action == "cancel":
                    result = self.server.uploads.cancel(upload_id)
                else:
                    return self.send(404, {"error": "未找到"})
            elif path == "/api/links/preview":
                result = self.server.links.preview(data.get("url"))
            elif path == "/api/import/link":
                result = self.server.links.save(s, self.server.extractions, data)
            elif path == "/api/import/text":
                result = s.import_text(data.get("title", ""), data.get("text", ""))
            elif path == "/api/import/file":
                name = data.get("name", "")
                if not isinstance(name, str) or Path(name).name != name or len(name) > 200 or name in {"", ".", ".."}:
                    raise ValueError("文件名无效")
                content = base64.b64decode(data.get("content", ""), validate=True)
                if not content: raise ValueError("文件为空")
                if len(content) > self.server.uploads.chunk_bytes:
                    raise ValueError("旧版上传接口只支持小文件；大文件请使用分块上传")
                with tempfile.TemporaryDirectory() as d:
                    p = Path(d) / name
                    p.write_bytes(content)
                    result = s.import_file(p)
                if result['kind'] == 'media' and result['status'] == 'WAITING_INPUT':
                    self.server.extractions.start(result['id'])
            elif path == "/api/tasks":
                result = s.create_task(
                    data.get("source_id"), data.get("purpose", ""), source_ids=data.get("source_ids"),
                    title=data.get("title"), creation_key=data.get("creation_key"),
                    capability_category=data.get("capability_category"),
                    pinned_version_id=data.get("pinned_version_id"),
                    link_previews=data.get("link_previews"),
                    project=data.get("project"),
                )
            else:
                parts = path.strip("/").split("/")
                if len(parts) != 4 or parts[0] != "api": return self.send(404, {"error": "未找到"})
                _, category, item, action = parts
                item = int(item)
                if category == "sources" and action == "transcript":
                    result = s.add_transcript(item, data.get("text", ""), data.get("method", "manual_transcript"))
                elif category == "sources" and action == "extract":
                    result = self.server.extractions.start(item, force=data.get('force') is True)
                elif category == "tasks" and action == "trial":
                    result = s.record_trial(item, data)
                elif category == "tasks" and action in ("handoff", "draft"):
                    task = s.get_task(item)
                    if not (task["capability_category"] or task["project"]) or task["status"] not in ("WAITING_RESULT", "WAITING_REVIEW"):
                        raise ValueError("请在项目或企业任务的回填、待审核阶段使用本地交接")
                    if type(data.get("expected_version")) is not int or data["expected_version"] != task["version"]:
                        raise ValueError("任务版本已变化，请刷新后重试")
                    if data.get("expected_status", task["status"]) != task["status"]:
                        raise ValueError("审核状态已变化，请刷新任务并核对最新意见")
                    packet = s.packet_for(task)
                    if action == "handoff":
                        result = handoff.prepare(s.root, task, packet)
                    else:
                        result = {"result": handoff.read_result(s.root, task, packet)}
                elif category == "tasks" and action == "preview":
                    result = s.preview_result(item, data.get("result"))
                elif category == "tasks" and action == "result":
                    result = s.submit_result(item, data.get("result"), expected_version=data.get("expected_version"),
                                             expected_status=data.get("expected_status"))
                elif category == "tasks" and action == "review":
                    if not isinstance(data.get("expected_version"), int) or isinstance(data.get("expected_version"), bool):
                        raise ValueError("缺少审核版本，请刷新页面后重试")
                    result = s.review_task(item, data.get("decision"), data.get("note", ""), expected_version=data["expected_version"])
                elif category == "tasks" and action == "export": result = s.export_task(item)
                elif category == "tasks" and action == "feedback": result = s.feedback(item, data.get("text", ""))
                else: return self.send(404, {"error": "未找到"})
            self.send(200, result)
        except (ValueError, KeyError, TypeError, binascii.Error, FileNotFoundError) as e:
            self.send(400, {"error": str(e)})
        except Exception:
            traceback.print_exc()
            self.send(500, {"error": "操作失败，已保留原有资料；请检查本地日志"})

def main():
    parser = argparse.ArgumentParser(description="DistillDesk · local evidence workbench")
    parser.add_argument("--port", type=int, default=8796, help="localhost port (default 8796, 0 = auto)")
    workspace = parser.add_mutually_exclusive_group()
    workspace.add_argument("--data", type=Path, help="dedicated directory for private data")
    workspace.add_argument("--demo", action="store_true", help="open the offline, fictional sample workspace")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port must be in 0..65535")
    os.umask(0o077)
    data = args.data or ROOT / "data"
    try:
        if args.demo:
            from scripts.demo import build
            data = ROOT / ".demo"
            build(data)
        server = Server(("127.0.0.1", args.port), data)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"DistillDesk: {exc}  Try --port 0 for a free port.\n")
    with server:
        route = "#tasks" if server.demo else ""
        print(f"DistillDesk {__version__}  http://127.0.0.1:{server.server_port}/{route}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
