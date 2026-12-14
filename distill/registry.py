"""Read enterprise assets from their result versions and append human trial records."""

import json
from datetime import datetime, timezone


def init_db(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS capability_trials (
            id INTEGER PRIMARY KEY,
            task_id INTEGER NOT NULL,
            version INTEGER NOT NULL,
            asset_index INTEGER NOT NULL CHECK(asset_index >= 0),
            case_description TEXT NOT NULL,
            observed_result TEXT NOT NULL,
            reviewer TEXT NOT NULL,
            evidence_ref TEXT NOT NULL,
            verdict TEXT NOT NULL CHECK(verdict IN ('pass', 'fail', 'inconclusive')),
            creation_key TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            FOREIGN KEY(task_id, version) REFERENCES task_versions(task_id, version)
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS capability_trials_asset
        ON capability_trials(task_id, version, asset_index, id)
    """)


def _asset_id(task_id, version, asset_index):
    return "T{}-V{}-A{}".format(task_id, version, asset_index + 1)


def list_assets(conn):
    """Project only the latest version per task, without loading source documents."""
    stats = {}
    for row in conn.execute("""
        SELECT t.task_id, t.version, t.asset_index, s.trial_count, t.verdict
        FROM capability_trials t JOIN (
            SELECT max(id) AS last_id, count(*) AS trial_count
            FROM capability_trials GROUP BY task_id, version, asset_index
        ) s ON t.id = s.last_id
    """):
        stats[(row["task_id"], row["version"], row["asset_index"])] = (
            row["trial_count"], row["verdict"]
        )

    assets = []
    for row in conn.execute("""
        SELECT t.id, t.title, t.status, t.updated_at, t.capability_category,
               v.version, v.result_json
        FROM tasks t JOIN task_versions v ON v.task_id = t.id
        LEFT JOIN task_items i ON i.task_id=t.id
        WHERE i.trashed_at IS NULL AND t.capability_category IS NOT NULL AND v.version = (
            SELECT max(version) FROM task_versions WHERE task_id = t.id
        )
        ORDER BY t.updated_at DESC, t.id DESC
    """):
        result = json.loads(row["result_json"])
        for index, asset in enumerate(result["capability_assets"]):
            key = (row["id"], row["version"], index)
            count, last_verdict = stats.get(key, (0, None))
            assets.append({
                "asset_id": _asset_id(*key),
                "task_id": row["id"],
                "version": row["version"],
                "asset_index": index,
                "task_title": row["title"],
                "title": asset["title"],
                "limitations": asset["limitations"],
                "capability_category": row["capability_category"],
                "status": row["status"],
                "updated_at": row["updated_at"],
                "evidence_count": len(asset["evidence"]),
                "trial_count": count,
                "last_verdict": last_verdict,
            })
    return assets


def _trial(row):
    record = dict(row)
    record.pop("creation_key")
    record["asset_id"] = _asset_id(row["task_id"], row["version"], row["asset_index"])
    return record


def trials(conn, task_id):
    return [_trial(row) for row in conn.execute(
        "SELECT * FROM capability_trials WHERE task_id = ? ORDER BY id DESC", (task_id,)
    )]


_TEXT_FIELDS = {
    "case_description": "真实案例",
    "observed_result": "实际结果",
    "reviewer": "负责人",
    "evidence_ref": "证据位置",
    "verdict": "实践结论",
    "creation_key": "提交标识",
}


def record_trial(conn, task, body):
    """Called under the same immediate transaction that read the latest task."""
    if not isinstance(body, dict) or body.keys() - (_TEXT_FIELDS.keys() | {"expected_version", "asset_index"}):
        raise ValueError("实践记录格式有误，请使用当前版本的表单")
    version = body.get("expected_version")
    index = body.get("asset_index")
    if type(version) is not int or version < 1 or type(index) is not int or index < 0:
        raise ValueError("请指定有效的结果版本和能力序号")
    fields = {"task_id": task["id"], "version": version, "asset_index": index}
    for field, label in _TEXT_FIELDS.items():
        value = body.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError("请填写" + label)
        fields[field] = value.strip()
    if fields["verdict"] not in {"pass", "fail", "inconclusive"}:
        raise ValueError("实践结论请选择通过、未通过或待确认")
    if len(fields["creation_key"]) > 200:
        raise ValueError("提交标识过长")

    previous = conn.execute(
        "SELECT * FROM capability_trials WHERE creation_key = ?", (fields["creation_key"],)
    ).fetchone()
    if previous:
        if any(previous[name] != value for name, value in fields.items()):
            raise ValueError("该提交标识已有其他实践记录，请刷新后重试")
        return _trial(previous)

    latest = task["result"]
    if not task["capability_category"] or not latest:
        raise ValueError("请选择已回填的企业能力任务")
    if latest["version"] != version:
        raise ValueError("结果版本已变化，请重新打开本次要验证的能力")
    if task["status"] not in {"APPROVED", "EXPORTED"} or latest["status"] != "APPROVED":
        raise ValueError("请先完成人工审核，再记录实践结果")
    if index >= len(latest["result"]["capability_assets"]):
        raise ValueError("该版本中没有选定的能力")

    fields["created_at"] = datetime.now(timezone.utc).isoformat()
    inserted = conn.execute("""
        INSERT INTO capability_trials (
            task_id, version, asset_index, case_description, observed_result,
            reviewer, evidence_ref, verdict, creation_key, created_at
        ) VALUES (
            :task_id, :version, :asset_index, :case_description, :observed_result,
            :reviewer, :evidence_ref, :verdict, :creation_key, :created_at
        )
    """, fields)
    conn.execute("""
        INSERT INTO events(task_id, source_id, step, status, created_at)
        VALUES (?, ?, 'record_trial', ?, ?)
    """, (task["id"], task["source_id"], fields["verdict"], fields["created_at"]))
    return _trial(dict(fields, id=inserted.lastrowid))
