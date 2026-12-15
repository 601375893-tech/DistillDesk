"""Load curated offline examples. Run with python3 -m community.kits --help."""

import argparse
import hashlib
import json
import shlex
from contextlib import closing
from copy import deepcopy
from pathlib import Path

from distill import Store

KITS = Path(__file__).with_name("kits")
PUBLIC = ("id", "title", "industry", "kind", "summary", "purpose", "source_text",
          "mode", "category", "template", "review", "input", "output", "direction",
          "skill", "try_prompt", "track", "materials", "keywords")


def active_kits():
    """Use the same catalog for the desktop payload, HTTP requests and CLI."""
    for path in sorted(KITS.glob("*.json")):
        kit = json.loads(path.read_text(encoding="utf-8"))
        if kit["track"] == "general":
            yield path, kit


def _kits():
    kits = {}
    for _, kit in active_kits():
        if kit["id"] in kits:
            raise ValueError(f"案例编号重复 {kit['id']}")
        kits[kit["id"]] = kit
    return kits


def catalog():
    """Public template fields, excluding the proposed result and internal metadata."""
    return [{field: kit.get(field, "") for field in PUBLIC} for kit in _kits().values()]


def bind_evidence(task, result):
    """Resolve quotes against this task's pinned snapshot, never a fixture database."""
    data = deepcopy(result)

    def bind(row, kind):
        quote = row["quote"]
        matches = [s for s in task["segments"] if quote and quote in s["text"]]
        if len(matches) != 1:
            raise ValueError("示例引文无法唯一定位，请核对原文与片段")
        segment = matches[0]
        row["segment_id"] = segment["id"]
        if kind != "card":
            row["source_id"] = segment["source_id"]
            field = "locator" if kind == "project" else "extraction_version_id"
            row[field] = segment[field]

    def enterprise(node):
        if isinstance(node, list):
            for value in node:
                enterprise(value)
        elif isinstance(node, dict):
            if "quote" in node:
                bind(node, "enterprise")
            else:
                for value in node.values():
                    enterprise(value)

    for card in data.get("cards", []):
        bind(card, "card")
    for row in data.get("evidence", []):
        bind(row, "project")
    enterprise(data.get("capability_assets", []))
    return data


def instantiate_example(store, key, sources, task_args, build_result):
    """Retry an interrupted import, but never resubmit after any human review."""
    # Avoid Store.import_text's normal auto-restore on a retry. All writes go
    # through Store; the same workspace lock serializes concurrent HTTP clicks.
    digests = [hashlib.sha256(text.strip().encode("utf-8")).hexdigest() for _, text in sources]
    with store._lock:
        with closing(store._connect()) as conn:
            existing = conn.execute("SELECT id FROM tasks WHERE creation_key=?", (key,)).fetchone()
            if not existing:
                for digest in digests:
                    row = conn.execute("""
                        SELECT i.trashed_at, (SELECT text_hash FROM extraction_versions
                            WHERE source_id=s.id ORDER BY version DESC LIMIT 1) AS latest
                        FROM sources s LEFT JOIN library_items i ON i.source_id=s.id
                        WHERE s.sha256=?""", (digest,)).fetchone()
                    if row and row["trashed_at"]:
                        raise ValueError("示例原文在资料回收站，请先还原")
                    if row and row["latest"] != digest:
                        raise ValueError("示例原文已有不同的文字版本，请改用独立示例库")
        if existing:
            task = store.get_task(existing["id"])
            if [s["sha256"] for s in task["sources"]] != digests:
                raise ValueError("该案例编号已有其他来源，已保留原有任务")
            if task["version"]:
                return task
            ids = task["source_ids"]
        else:
            ids = [store.import_text(title, text)["id"] for title, text in sources]
        task = store.create_task(source_ids=ids, creation_key=key, **task_args(ids))
        if not task["version"]:
            result = build_result(task)
            store.submit_result(task["id"], result, expected_version=0, expected_status="WAITING_RESULT")
        return store.get_task(task["id"])


def instantiate(store, kit_id):
    kit = _kits().get(kit_id) if isinstance(kit_id, str) else None
    if kit is None:
        raise ValueError("未知案例")

    def task_args(ids):
        args = {"title": "示例 · " + kit["title"], "purpose": kit["purpose"]}
        if kit["kind"] == "enterprise":
            args["capability_category"] = kit["category"]
        elif kit["kind"] == "project":
            args["project"] = dict(kit["brief"], mode=kit["mode"],
                                   references=[{"source_id": ids[0], "use": kit["purpose"]}])
        return args

    return instantiate_example(
        store, "community:" + kit_id, [("虚构原文 · " + kit["title"], kit["source_text"])],
        task_args, lambda task: bind_evidence(task, kit["result"]),
    )


def main():
    parser = argparse.ArgumentParser(description="在新目录建立离线案例库，每项仅提交待审草稿。")
    parser.add_argument("--data", type=Path, required=True, help="尚不存在的目录")
    parser.add_argument("--kit", choices=list(_kits()), action="append", help="可多次指定，默认导入全部")
    args = parser.parse_args()
    target = args.data.expanduser().absolute()
    try:
        target.mkdir(mode=0o700, parents=True)
    except FileExistsError:
        parser.error("目标目录已存在，请指定一个新目录")
    except OSError as exc:
        parser.error(str(exc))
    store = Store(target)
    for key in dict.fromkeys(args.kit or _kits()):
        task = instantiate(store, key)
        print(task["id"], task["status"], task["title"])
    print("python3 server.py --port 0 --data " + shlex.quote(str(target)))


if __name__ == "__main__":
    main()
