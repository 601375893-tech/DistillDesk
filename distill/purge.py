"""Irreversible library removal. Never follow a caller-supplied filesystem path."""
import re
import shutil
from pathlib import Path

from . import library


def init_db(conn):
    # Delete files only after the source transaction commits. A restart can
    # finish interrupted cleanup without restoring the library record.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pending_file_cleanup (
            area TEXT NOT NULL, owner TEXT NOT NULL, filename TEXT NOT NULL,
            identity TEXT NOT NULL,
            PRIMARY KEY (area, owner, filename)
        )
    """)


def _target(root, area, owner, filename):
    if area == "originals":
        if not re.fullmatch(r"[a-f0-9]{64}", owner) or not re.fullmatch(r"[A-Za-z0-9._-]+", filename) or filename in (".", ".."):
            raise ValueError("资料副本路径异常，已停止删除")
    elif area != "extractions" or not re.fullmatch(r"[a-f0-9]{32}", owner) or filename:
        raise ValueError("识别目录异常，已停止删除")
    base = root / area
    folder = base / owner
    path = folder / filename if filename else folder
    if base.is_symlink() or folder.is_symlink() or path.is_symlink():
        raise ValueError("资料路径包含符号链接，已停止删除")
    if path.exists() and not (path.is_file() if filename else path.is_dir()):
        raise ValueError("资料副本类型异常，已停止删除")
    return path


def _identity(path):
    info = path.lstat()
    return f"{info.st_dev}:{info.st_ino}"


def _schedule(conn, root, area, owner, filename="", original=None):
    target = _target(root, area, owner, filename)
    if original is not None and target.absolute() != original.absolute():
        raise ValueError("原件不在当前资料库的存储目录内，已停止删除")
    try:
        identity = _identity(target)
    except FileNotFoundError:
        return
    conn.execute("""
        INSERT INTO pending_file_cleanup VALUES (?,?,?,?)
        ON CONFLICT(area,owner,filename) DO UPDATE SET identity=excluded.identity
    """, (area, owner, filename, identity))


def cleanup(conn, root):
    """Called under a write lock. Never unlink an original adopted by a fresh import."""
    pending = conn.execute("SELECT area,owner,filename,identity FROM pending_file_cleanup").fetchall()
    remaining = 0
    for area, owner, filename, identity in pending:
        try:
            target = _target(root, area, owner, filename)
            try:
                unchanged = _identity(target) == identity
            except FileNotFoundError:
                unchanged = False
            if unchanged and area == "originals":
                live = conn.execute("SELECT path FROM sources WHERE sha256=?", (owner,)).fetchone()
                if not live or not target.samefile(live["path"]):
                    target.unlink(missing_ok=True)
                    try:
                        target.parent.rmdir()  # Only if empty. Other files are never removed.
                    except OSError:
                        pass
            elif unchanged:
                shutil.rmtree(target)
        except (OSError, ValueError):
            remaining += 1
            continue
        conn.execute("DELETE FROM pending_file_cleanup WHERE area=? AND owner=? AND filename=?",
                     (area, owner, filename))
    return remaining


def remove(conn, root, body, refresh_task):
    if set(body) != {"action", "source_ids", "confirm"} or body.get("confirm") != "永久删除":
        raise ValueError("请输入「永久删除」确认本次操作")
    ids = library.require_active(conn, body["source_ids"], trashed=True)
    has_jobs = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='extraction_jobs'").fetchone()
    for sid in ids:
        row = conn.execute("SELECT title,path,sha256 FROM sources WHERE id=?", (sid,)).fetchone()
        links = conn.execute("SELECT task_id,source_version_id FROM task_sources WHERE source_id=?", (sid,)).fetchall()
        for link in links:
            if link["source_version_id"] is None:
                # A folder may have finished extracting since the last task view.
                task = refresh_task(conn, link["task_id"])
                if task["status"] == "WAITING_INPUT":
                    raise ValueError(f"任务 #{link['task_id']} 还在等待证据。请先补齐任务证据，或取消勾选资料 #{sid}。")
        path = Path(row["path"])
        _schedule(conn, root, "originals", row["sha256"], path.name, path)
        if has_jobs:
            for job in conn.execute("SELECT id,status FROM extraction_jobs WHERE source_id=?", (sid,)):
                if job["status"] in ("QUEUED", "RUNNING"):
                    raise ValueError(f"资料 #{sid} 仍在识别中，请等待完成后再永久删除")
                _schedule(conn, root, "extractions", job["id"])
            conn.execute("DELETE FROM extraction_jobs WHERE source_id=?", (sid,))
        conn.execute("DELETE FROM events WHERE task_id IS NULL AND source_id=?", (sid,))
        if not links:
            conn.execute("DELETE FROM sources WHERE id=?", (sid,))
            continue

        # Historical tasks reference the immutable segment IDs and source ID by
        # foreign key. Keep only that anchor, checksum and already pinned versions.
        conn.execute("DELETE FROM source_links WHERE source_id=?", (sid,))
        conn.execute("DELETE FROM library_items WHERE source_id=?", (sid,))
        conn.execute("DELETE FROM library_members WHERE source_id=?", (sid,))
        conn.execute("""
            DELETE FROM extraction_versions WHERE source_id=? AND id NOT IN
            (SELECT source_version_id FROM task_sources WHERE source_id=?)
        """, (sid, sid))
        conn.execute("INSERT INTO pinned_source_hashes VALUES (?,?)", (sid, row["sha256"]))
        conn.execute("""
            UPDATE tasks SET title='历史任务 #' || id
            WHERE source_id=? AND (title IS NULL OR title=?)
              AND (SELECT count(*) FROM task_sources WHERE task_id=tasks.id)=1
        """, (sid, row["title"]))
        conn.execute("""
            UPDATE sources SET sha256='purged:' || id, title='历史证据', path='', kind='history',
                               status='PURGED', created_at='', updated_at='' WHERE id=?
        """, (sid,))
    return {"count": len(ids)}
