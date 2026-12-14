"""Source organisation lives beside the immutable originals and task evidence."""
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

from .media import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS, VIDEO_EXTENSIONS


def init_db(conn):
    for table in ("library_categories", "library_collections"):
        conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {table} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                name_key TEXT NOT NULL UNIQUE
            )
        """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS library_items (
            source_id INTEGER PRIMARY KEY REFERENCES sources(id) ON DELETE CASCADE,
            category_id INTEGER REFERENCES library_categories(id) ON DELETE SET NULL,
            trashed_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS library_members (
            collection_id INTEGER NOT NULL REFERENCES library_collections(id) ON DELETE CASCADE,
            source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
            PRIMARY KEY(collection_id, source_id)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS task_sources_by_source ON task_sources(source_id)")
    # Preserve the checksum of pinned task evidence independently of import deduplication.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pinned_source_hashes (
            source_id INTEGER PRIMARY KEY REFERENCES sources(id) ON DELETE CASCADE,
            sha256 TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS source_links (
            id INTEGER PRIMARY KEY,
            source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
            url TEXT NOT NULL,
            kind TEXT NOT NULL,
            method TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            UNIQUE(source_id,url,kind,method,sha256)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS task_links (
            task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            link_id INTEGER NOT NULL REFERENCES source_links(id) ON DELETE CASCADE,
            PRIMARY KEY(task_id,link_id)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS task_links_by_link ON task_links(link_id)")


def validate_origin(origin):
    if origin is None:
        return
    fields = ("url", "kind", "method", "fetched_at", "sha256")
    if not isinstance(origin, dict) or not all(isinstance(origin.get(k), str) for k in fields):
        raise ValueError("链接来源信息不完整")
    url = urlsplit(origin["url"])
    if url.scheme not in ("http", "https") or not url.hostname or url.username is not None:
        raise ValueError("链接来源无效")
    if origin["kind"] not in {"article", "product", "video", "audio"} or origin["method"] not in {
        "web_article", "web_product", "web_transcript", "web_description",
        "web_subtitles", "web_media", "manual",
    }:
        raise ValueError("不支持的链接类型或提取方式")


def add_origin(conn, source_id, origin):
    """Preserve the first capture of each distinct acquisition of the same bytes."""
    if origin is None:
        return
    conn.execute("""
        INSERT INTO source_links(source_id,url,kind,method,fetched_at,sha256)
        VALUES(:source_id,:url,:kind,:method,:fetched_at,:sha256)
        ON CONFLICT(source_id,url,kind,method,sha256) DO NOTHING
    """, dict(origin, source_id=source_id))


def pin_links(conn, task_id):
    """A later import with identical contents must not alter existing task packets."""
    conn.execute("""
        INSERT INTO task_links(task_id,link_id)
        SELECT ts.task_id,l.id FROM task_sources ts JOIN source_links l ON l.source_id=ts.source_id
        WHERE ts.task_id=?
    """, (task_id,))


def attach_links(conn, sources, *, task_id=None, source_id=None):
    query = "SELECT l.source_id,l.url,l.kind,l.method,l.fetched_at,l.sha256 FROM source_links l"
    args = ()
    if task_id is not None:
        query += " JOIN task_links t ON t.link_id=l.id WHERE t.task_id=?"
        args = (task_id,)
    elif source_id is not None:
        query += " WHERE l.source_id=?"
        args = (source_id,)
    for row in conn.execute(query + " ORDER BY l.id", args):
        link = dict(row)
        source = sources.get(link.pop("source_id"))
        if source is not None:
            source.setdefault("links", []).append(link)


def _media_type(source):
    if source["kind"] in ("text", "markdown"):
        return "text"
    suffix = Path(source["path"]).suffix.lower()
    if source["kind"] == "media":
        if suffix in IMAGE_EXTENSIONS:
            return "image"
        if suffix in AUDIO_EXTENSIONS:
            return "audio"
        if suffix in VIDEO_EXTENSIONS:
            return "video"
    return "text" if suffix in (".srt", ".vtt") else "document"


def snapshot(conn):
    """Read summaries and complete memberships in one consistent read transaction."""
    categories = [dict(r) for r in conn.execute("SELECT id,name FROM library_categories ORDER BY id")]
    collections = {
        r["id"]: dict(r, source_ids=[])
        for r in conn.execute("SELECT id,name FROM library_collections ORDER BY id")
    }
    tasks = [dict(r) for r in conn.execute("""
        SELECT t.id, COALESCE(t.title, s.title) AS title
        FROM tasks t JOIN sources s ON s.id=t.source_id
        LEFT JOIN task_items ti ON ti.task_id=t.id
        WHERE ti.trashed_at IS NULL ORDER BY t.id DESC
    """)]
    sources = {}
    for row in conn.execute("""
        SELECT s.id,s.title,s.kind,s.kind AS type,s.sha256,s.path,s.status,s.created_at,s.updated_at,
               i.category_id,i.trashed_at,
               (SELECT count(*) FROM segments WHERE source_id=s.id) AS segment_count
        FROM sources s LEFT JOIN library_items i ON i.source_id=s.id
        WHERE s.status <> 'PURGED' ORDER BY s.id
    """):
        sources[row["id"]] = dict(row, media_type=_media_type(row), collection_ids=[], task_ids=[])
    attach_links(conn, sources)
    for tid, sid in conn.execute("SELECT task_id,source_id FROM task_sources ORDER BY task_id DESC"):
        if sid in sources:
            sources[sid]["task_ids"].append(tid)
    for item in sources.values():
        item["task_count"] = len(item["task_ids"])
    for cid, sid in conn.execute("SELECT collection_id,source_id FROM library_members ORDER BY rowid"):
        collections[cid]["source_ids"].append(sid)
        sources[sid]["collection_ids"].append(cid)
    return {"sources": list(sources.values()), "categories": categories,
            "collections": list(collections.values()), "tasks": tasks}


def _id(value):
    if type(value) is not int or not 0 < value < 2**63:
        raise ValueError("编号必须为有效的正整数")
    return value


def require_active(conn, source_ids, *, trashed=False):
    """Validate the entire selection before changing any member, even for large folders."""
    if not isinstance(source_ids, list) or not source_ids:
        raise ValueError("请至少选择一份资料")
    ids = list(dict.fromkeys(_id(v) for v in source_ids))
    for start in range(0, len(ids), 900):
        chunk = ids[start:start + 900]
        marks = ",".join("?" for _ in chunk)
        rows = conn.execute(f"""
            SELECT i.trashed_at FROM sources s LEFT JOIN library_items i ON i.source_id=s.id
            WHERE s.status <> 'PURGED' AND s.id IN ({marks})
        """, chunk).fetchall()
        if len(rows) != len(chunk):
            raise ValueError("选中的资料不存在，请刷新资料库")
        if any((row["trashed_at"] is not None) != trashed for row in rows):
            if trashed:
                raise ValueError("只能对回收站中的资料执行此操作，请刷新资料库")
            raise ValueError("选中资料已在回收站，请先恢复后再操作")
    return ids


def restore_on_import(conn, source_id):
    return conn.execute(
        "UPDATE library_items SET trashed_at=NULL WHERE source_id=? AND trashed_at IS NOT NULL",
        (source_id,),
    ).rowcount == 1


_FIELDS = {
    "create_category": {"name"},
    "create_and_categorize": {"name", "source_ids"},
    "rename_category": {"category_id", "name"},
    "delete_category": {"category_id"},
    "categorize": {"source_ids", "category_id"},
    "trash": {"source_ids"},
    "restore": {"source_ids"},
    "create_collection": {"name", "source_ids"},
    "rename_collection": {"collection_id", "name"},
    "delete_collection": {"collection_id"},
    "add_to_collection": {"collection_id", "source_ids"},
    "remove_from_collection": {"collection_id", "source_ids"},
}


def manage(conn, body, now):
    """Caller holds a BEGIN IMMEDIATE transaction. No operation deletes a source."""
    action = body.get("action") if isinstance(body, dict) else None
    if not isinstance(action, str) or action not in _FIELDS:
        raise ValueError("未知的资料库操作")
    if body.keys() - {"action"} != _FIELDS[action]:
        raise ValueError("资料库操作参数不完整或包含未知字段")
    ids = None
    if "source_ids" in body:
        ids = require_active(conn, body["source_ids"], trashed=action == "restore")
    if action in ("trash", "restore"):
        conn.executemany("""
            INSERT INTO library_items(source_id,trashed_at) VALUES(?,?)
            ON CONFLICT(source_id) DO UPDATE SET trashed_at=excluded.trashed_at
        """, ((sid, now if action == "trash" else None) for sid in ids))
        return {"count": len(ids)}

    return manage_groups(conn, body, ids)


def manage_groups(conn, body, ids, *, tasks=False):
    """Both libraries use the same operations, with disjoint tables and IDs."""
    prefix, id_field = ("task", "task_id") if tasks else ("library", "source_id")
    action = body["action"]
    if action.endswith("_category") or action in ("categorize", "create_and_categorize"):
        table, field, label = prefix + "_categories", "category_id", "分类"
    else:
        table, field, label = prefix + "_collections", "collection_id", "合集"
    item = body.get(field)
    if field in body and not (action == "categorize" and item is None):
        if not conn.execute(f"SELECT 1 FROM {table} WHERE id=?", (_id(item),)).fetchone():
            raise ValueError(label + "不存在，请刷新资料库")
    if action.startswith("delete_"):
        conn.execute(f"DELETE FROM {table} WHERE id=?", (item,))
        return {"id": item}
    if "name" in body:
        raw = body["name"]
        name = raw.strip() if isinstance(raw, str) else ""
        if not name or len(name) > 80 or not name.isprintable():
            raise ValueError(label + "名称请填写 1 至 80 个可见字符")
        key = unicodedata.normalize("NFKC", name).casefold()
        existing = conn.execute(f"SELECT id FROM {table} WHERE name_key=?", (key,)).fetchone()
        if existing and existing["id"] != item:
            raise ValueError(label + "名称已存在，请更换名称")
        if action.startswith("rename_"):
            conn.execute(f"UPDATE {table} SET name=?,name_key=? WHERE id=?", (name, key, item))
            return {"id": item}
        item = conn.execute(f"INSERT INTO {table}(name,name_key) VALUES(?,?)", (name, key)).lastrowid
        if action == "create_category":
            return {"id": item}

    if action in ("categorize", "create_and_categorize"):
        conn.executemany(f"""
            INSERT INTO {prefix}_items({id_field},category_id) VALUES(?,?)
            ON CONFLICT({id_field}) DO UPDATE SET category_id=excluded.category_id
        """, ((sid, item) for sid in ids))
        return {"id": item} if action == "create_and_categorize" else {"count": len(ids)}

    if action == "remove_from_collection":
        sql = f"DELETE FROM {prefix}_members WHERE collection_id=? AND {id_field}=?"
    else:
        sql = f"INSERT OR IGNORE INTO {prefix}_members(collection_id,{id_field}) VALUES(?,?)"
    count = conn.executemany(sql, ((item, sid) for sid in ids)).rowcount
    return {"id": item} if action == "create_collection" else {"count": count}
