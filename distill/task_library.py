"""Task organisation and lifecycle, separate from the source library."""
from . import library


def init_db(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS task_projects (
            task_id INTEGER PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
            mode TEXT NOT NULL CHECK(mode IN ('plan','A','B','C')),
            brief_json TEXT NOT NULL,
            brief_only INTEGER NOT NULL CHECK(brief_only IN (0,1))
        )
    """)
    for table in ("task_categories", "task_collections"):
        conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {table} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                name_key TEXT NOT NULL UNIQUE
            )
        """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS task_items (
            task_id INTEGER PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
            category_id INTEGER REFERENCES task_categories(id) ON DELETE SET NULL,
            trashed_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS task_members (
            collection_id INTEGER NOT NULL REFERENCES task_collections(id) ON DELETE CASCADE,
            task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            PRIMARY KEY(collection_id, task_id)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS task_members_by_task ON task_members(task_id)")


def snapshot(conn):
    """Include trashed tasks and their groups, without loading results or evidence."""
    categories = [dict(r) for r in conn.execute("SELECT id,name FROM task_categories ORDER BY id")]
    collections = {
        r["id"]: dict(r, task_ids=[])
        for r in conn.execute("SELECT id,name FROM task_collections ORDER BY id")
    }
    tasks = {}
    for row in conn.execute("""
        SELECT t.id, COALESCE(t.title, s.title) AS title, t.status, t.purpose,
               t.capability_category, p.mode AS project_mode, t.created_at, t.updated_at, i.category_id, i.trashed_at,
               (SELECT count(*) FROM task_sources ts WHERE ts.task_id=t.id) AS source_count,
               COALESCE(v.version,0) AS version, v.status AS latest_version_status
        FROM tasks t JOIN sources s ON s.id=t.source_id
        LEFT JOIN task_projects p ON p.task_id=t.id
        LEFT JOIN task_items i ON i.task_id=t.id
        LEFT JOIN task_versions v ON v.task_id=t.id AND v.version=(
            SELECT max(version) FROM task_versions WHERE task_id=t.id
        )
        ORDER BY t.updated_at DESC, t.id DESC
    """):
        tasks[row["id"]] = dict(row, collection_ids=[])
    for cid, tid in conn.execute("SELECT collection_id,task_id FROM task_members ORDER BY rowid"):
        collections[cid]["task_ids"].append(tid)
        tasks[tid]["collection_ids"].append(cid)
    return {"tasks": list(tasks.values()), "categories": categories, "collections": list(collections.values())}


def _chunks(ids):
    for start in range(0, len(ids), 900):
        chunk = ids[start:start + 900]
        yield chunk, ",".join("?" for _ in chunk)


def require_active(conn, task_ids, *, trashed=False):
    if not isinstance(task_ids, list) or not task_ids:
        raise ValueError("请至少选择一项任务")
    ids = list(dict.fromkeys(library._id(v) for v in task_ids))
    for chunk, marks in _chunks(ids):
        rows = conn.execute(f"""
            SELECT i.trashed_at FROM tasks t LEFT JOIN task_items i ON i.task_id=t.id
            WHERE t.id IN ({marks})
        """, chunk).fetchall()
        if len(rows) != len(chunk):
            raise ValueError("选中的任务不存在，请刷新任务列表")
        if any((row["trashed_at"] is not None) != trashed for row in rows):
            if trashed:
                raise ValueError("只能对回收站中的任务执行此操作，请刷新任务列表")
            raise ValueError("选中任务已在回收站，请先还原后再操作")
    return ids


def _purge(conn, ids):
    """Remove task records and only their unshared, already-purged source history."""
    archived = set()
    for chunk, marks in _chunks(ids):
        archived.update(r[0] for r in conn.execute(f"""
            SELECT DISTINCT s.id FROM task_sources ts JOIN sources s ON ts.source_id=s.id
            WHERE s.status='PURGED' AND ts.task_id IN ({marks})
        """, chunk))
        # Trials restrict version deletion. Events would otherwise be detached
        # and appear as source-level events in other tasks.
        conn.execute(f"DELETE FROM capability_trials WHERE task_id IN ({marks})", chunk)
        conn.execute(f"DELETE FROM events WHERE task_id IN ({marks})", chunk)
        conn.execute(f"DELETE FROM tasks WHERE id IN ({marks})", chunk)

    for chunk, marks in _chunks(list(archived)):
        conn.execute(f"""
            DELETE FROM sources WHERE status='PURGED' AND id IN ({marks})
            AND NOT EXISTS (SELECT 1 FROM task_sources ts WHERE ts.source_id=sources.id)
        """, chunk)
        conn.execute(f"""
            DELETE FROM extraction_versions WHERE source_id IN ({marks})
            AND NOT EXISTS (
                SELECT 1 FROM task_sources ts WHERE ts.source_id=extraction_versions.source_id
                AND ts.source_version_id=extraction_versions.id
            )
        """, chunk)
    return {"count": len(ids)}


_FIELDS = {
    action: {"task_ids" if key == "source_ids" else key for key in fields}
    for action, fields in library._FIELDS.items()
}
_FIELDS["purge"] = {"task_ids", "confirm"}


def manage(conn, body, now):
    """Validate the entire request under the caller's BEGIN IMMEDIATE transaction."""
    action = body.get("action") if isinstance(body, dict) else None
    if not isinstance(action, str) or action not in _FIELDS:
        raise ValueError("未知的任务管理操作")
    if body.keys() - {"action"} != _FIELDS[action]:
        raise ValueError("任务管理参数不完整或包含未知字段")
    if action == "purge" and body["confirm"] != "永久删除":
        raise ValueError("请输入「永久删除」确认本次操作")
    ids = None
    if "task_ids" in body:
        ids = require_active(conn, body["task_ids"], trashed=action in ("restore", "purge"))
    if action == "purge":
        return _purge(conn, ids)
    if action in ("trash", "restore"):
        conn.executemany("""
            INSERT INTO task_items(task_id,trashed_at) VALUES(?,?)
            ON CONFLICT(task_id) DO UPDATE SET trashed_at=excluded.trashed_at
        """, ((tid, now if action == "trash" else None) for tid in ids))
        return {"count": len(ids)}

    return library.manage_groups(conn, body, ids, tasks=True)
