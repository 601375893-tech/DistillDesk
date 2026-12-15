"""Replay the fictional Friday retrospective in a fresh, isolated workspace."""
import argparse
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from community.kits import bind_evidence
from distill import Store

FIXTURES = Path(__file__).with_name("meeting")


def build(root):
    """Use one pinned meeting record for three independent drafts, never approve."""
    root = Path(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    store = Store(root)
    source = store.import_text(
        "周五项目复盘会 · 会议纪要",
        (FIXTURES / "minutes.txt").read_text(encoding="utf-8"),
    )
    ids = {}
    for kind in ("knowledge", "project", "enterprise"):
        demo = json.loads((FIXTURES / f"{kind}.json").read_text(encoding="utf-8"))
        result = demo.pop("result")
        if kind == "project":
            demo["project"]["references"] = [{"source_id": source["id"], "use": demo["purpose"]}]
        task = store.create_task(source_ids=[source["id"]], **demo)
        store.submit_result(task["id"], bind_evidence(task, result),
                            expected_version=0, expected_status="WAITING_RESULT")
        if store.get_task(task["id"])["status"] != "WAITING_REVIEW":
            raise RuntimeError(f"演示任务未到达待审状态 {kind}")
        ids[kind] = task["id"]
    return ids


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path, help="尚不存在的演示库目录")
    args = parser.parse_args()
    print(build(args.data))
