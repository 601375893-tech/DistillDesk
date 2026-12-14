import base64
import binascii
import json
import os
import re
import secrets
import shutil
import stat
import threading
import time
from pathlib import Path


DEFAULT_MAX_UPLOAD_BYTES = 20 * 1024 * 1024 * 1024
DEFAULT_CHUNK_BYTES = 4 * 1024 * 1024
_RESERVED_FREE_BYTES = 64 * 1024 * 1024
_SESSION_TTL_SECONDS = 24 * 60 * 60
_SESSION_FORMAT = "distilldesk-upload-v1"


class UploadManager:
    def __init__(self, root, max_file_bytes=DEFAULT_MAX_UPLOAD_BYTES, chunk_bytes=DEFAULT_CHUNK_BYTES):
        self.root = Path(root)
        if self.root.is_symlink():
            raise ValueError("上传目录不能是符号链接")
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_file_bytes = int(max_file_bytes)
        self.chunk_bytes = int(chunk_bytes)
        self._lock = threading.RLock()
        self.cleanup_expired()

    def create(self, name, size):
        safe_name = _safe_upload_name(name)
        if not isinstance(size, int) or isinstance(size, bool):
            raise ValueError("文件大小无效")
        if size <= 0:
            raise ValueError("文件为空")
        if size > self.max_file_bytes:
            raise ValueError("文件超过上限 %s" % _format_bytes(self.max_file_bytes))
        self._require_free_space(size * 2)
        upload_id = secrets.token_urlsafe(24)
        directory = self.root / upload_id
        with self._lock:
            directory.mkdir(mode=0o700)
            payload = directory / "payload"
            payload.mkdir(mode=0o700)
            data_path = payload / "upload.bin"
            data_path.touch()
            self._write_meta(directory, {"format": _SESSION_FORMAT, "id": upload_id, "name": safe_name,
                                         "size": size, "offset": 0, "state": "uploading"})
        return {"id": upload_id, "name": safe_name, "size": size, "offset": 0}

    def append_chunk(self, upload_id, offset, content):
        if not isinstance(offset, int) or isinstance(offset, bool):
            raise ValueError("上传偏移无效")
        if offset < 0:
            raise ValueError("上传偏移无效")
        if not isinstance(content, str) or not content:
            raise ValueError("分块内容为空")
        try:
            chunk = base64.b64decode(content, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("分块内容不是有效 base64") from exc
        if not chunk:
            raise ValueError("分块内容为空")
        if len(chunk) > self.chunk_bytes:
            raise ValueError("单个分块超过上限 %s" % _format_bytes(self.chunk_bytes))

        directory = self._directory(upload_id)
        with self._lock:
            meta = self._read_meta(directory)
            if meta.get("state") != "uploading":
                raise ValueError("上传会话已结束")
            data_path = directory / "payload" / "upload.bin"
            current = data_path.stat().st_size
            if offset != current or offset != meta["offset"]:
                raise ValueError("上传顺序不匹配，请重新开始")
            if current + len(chunk) > meta["size"]:
                raise ValueError("上传内容超过声明大小")
            self._require_free_space((meta["size"] - current) + meta["size"])
            with data_path.open("ab") as stream:
                stream.write(chunk)
                stream.flush()
                os.fsync(stream.fileno())
            meta["offset"] = current + len(chunk)
            self._write_meta(directory, meta)
            return {"id": upload_id, "offset": meta["offset"], "size": meta["size"]}

    def complete(self, upload_id):
        directory = self._directory(upload_id)
        with self._lock:
            meta = self._read_meta(directory)
            if meta.get("state") != "uploading":
                raise ValueError("上传会话已结束")
            data_path = directory / "payload" / "upload.bin"
            current = data_path.stat().st_size
            if current != meta["size"] or meta["offset"] != meta["size"]:
                raise ValueError("上传尚未完成")
            self._require_free_space(meta["size"])
            final_path = directory / "payload" / meta["name"]
            if final_path != data_path:
                if final_path.exists() or final_path.is_symlink():
                    raise ValueError("上传目录包含其他文件，不能覆盖")
                os.replace(str(data_path), str(final_path))
            self._write_meta(directory, {**meta, "state": "importing", "path": str(final_path)})
            return final_path

    def finish_cleanup(self, upload_id):
        with self._lock:
            directory = self._directory(upload_id)
            meta = self._read_meta(directory)
            if meta["state"] != "importing":
                raise ValueError("上传尚未完成")
            self._remove_session(directory, meta)

    def cancel(self, upload_id):
        directory = self._directory(upload_id)
        with self._lock:
            meta = self._read_meta(directory)
            if meta.get("state") == "importing":
                raise ValueError("资料正在入库，不能取消")
            self._remove_session(directory, meta)
        return {"id": upload_id, "cancelled": True}

    def cleanup_expired(self, ttl_seconds=_SESSION_TTL_SECONDS):
        deadline = time.time() - ttl_seconds
        with self._lock:
            for entry in self.root.iterdir():
                try:
                    directory = self._directory(entry.name)
                    if (directory / "meta.json").lstat().st_mtime >= deadline:
                        continue
                    self._remove_session(directory, self._read_meta(directory))
                except (OSError, ValueError):
                    # Unknown or damaged data is never a cleanup candidate.
                    continue

    @staticmethod
    def _remove_session(directory, meta):
        # Never recursively delete a directory, even if new files appear after validation.
        payload = directory / "payload"
        (payload / (meta["name"] if meta["state"] == "importing" else "upload.bin")).unlink()
        payload.rmdir()
        (directory / "meta.json").unlink()
        directory.rmdir()

    def _directory(self, upload_id):
        if not isinstance(upload_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32}", upload_id):
            raise ValueError("上传会话无效")
        directory = self.root / upload_id
        if self.root.is_symlink() or directory.is_symlink() or not directory.is_dir():
            raise ValueError("上传会话不存在或已过期")
        return directory

    def _read_meta(self, directory):
        invalid = "上传会话损坏，请重新开始"
        path = directory / "meta.json"
        payload = directory / "payload"
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 32768:
                raise ValueError(invalid)
            meta = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(meta, dict) or meta.get("format") != _SESSION_FORMAT or meta.get("id") != directory.name:
                raise ValueError(invalid)
            name, size, offset = meta.get("name"), meta.get("size"), meta.get("offset")
            if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9._\-\u4e00-\u9fff]{1,120}\.[A-Za-z0-9]{0,19}", name)
                    or name == ".." or type(size) is not int or type(offset) is not int
                    or size <= 0 or not 0 <= offset <= size or meta.get("state") not in ("uploading", "importing")):
                raise ValueError(invalid)
            importing = meta["state"] == "importing"
            data = payload / (name if importing else "upload.bin")
            if importing and (offset != size or meta.get("path") != str(data)):
                raise ValueError(invalid)
            if (payload.is_symlink() or set(directory.iterdir()) != {path, payload}
                    or list(payload.iterdir()) != [data]):
                raise ValueError(invalid)
            info = data.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != offset:
                raise ValueError(invalid)
        except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
            raise ValueError(invalid) from exc
        return meta

    def _write_meta(self, directory, meta):
        path = directory / "meta.json"
        tmp = directory / (".meta-" + secrets.token_hex(8) + ".json")
        tmp.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        os.replace(str(tmp), str(path))

    def _require_free_space(self, required):
        usage = shutil.disk_usage(str(self.root))
        if usage.free < required + _RESERVED_FREE_BYTES:
            raise ValueError("本机磁盘空间不足，无法继续上传")


def _safe_upload_name(name):
    if not isinstance(name, str):
        raise ValueError("文件名无效")
    name = Path(name).name.strip()
    if name in {"", ".", ".."} or len(name) > 200:
        raise ValueError("文件名无效")
    stem = Path(name).stem
    suffix = Path(name).suffix or ".bin"
    safe_stem = re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+", "-", stem).strip(".-")
    safe_suffix = re.sub(r"[^A-Za-z0-9.]+", "", suffix)
    if not safe_stem:
        safe_stem = "source"
    if not safe_suffix.startswith("."):
        safe_suffix = "." + safe_suffix
    safe_name = safe_stem[:120] + safe_suffix[:20]
    if safe_name in {"", ".", ".."}:
        raise ValueError("文件名无效")
    return safe_name


def _format_bytes(value):
    if value >= 1024 ** 3:
        return "%.1fGiB" % (value / 1024 ** 3)
    if value >= 1024 ** 2:
        return "%.1fMiB" % (value / 1024 ** 2)
    return "%dB" % value
