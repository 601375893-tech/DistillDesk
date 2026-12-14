"""Build a disposable, offline DistillDesk workspace from hand-written fixtures."""

import argparse
import json
import shlex
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
MARKER = ".distilldesk-demo-v1"

sys.path.insert(0, str(ROOT))
from distill import Store  # noqa: E402


def unpack(store, task, name):
    """Save the actual packet before supplying a hand-written response."""
    packet = store.task_packet(task["id"])
    (store.root / (name + ".md")).write_text(packet, encoding="utf-8")
    return json.loads((EXAMPLES / (name + ".json")).read_text(encoding="utf-8"))


def submit(store, task, result):
    preview = store.preview_result(task["id"], result)
    return store.submit_result(task["id"], result, expected_version=preview["version"],
                               expected_status=preview["status"])


def build(data):
    # Reserve an entirely new folder. Never initialize or modify an existing store.
    try:
        data.mkdir(mode=0o700)
    except FileExistsError:
        if (not data.is_symlink() and (data / MARKER).is_file()
                and (data / "distill.sqlite3").is_file()):
            print("Demo already exists. Kept all files and edits unchanged.")
            return
        raise ValueError("Destination exists. Choose a new folder with --data.") from None

    store = Store(data)
    ids = []
    for name in ("01-triage", "02-feedback", "03-replay", "04-design"):
        path = EXAMPLES / "notes" / (name + ".md")
        title = path.read_text(encoding="utf-8").splitlines()[0].removeprefix("# ")
        ids.append(store.import_file(path, title=title)["id"])
    for category, group in (("维护指南", ids[:1]), ("问题排查", ids[1:3]), ("产品设计", ids[3:])):
        store.manage_library(dict(action="create_and_categorize", name=category, source_ids=group))
    store.manage_library(dict(action="create_collection", name="折页笔记 · 导出体验", source_ids=ids))
    print("1/4  Imported four fictional notes. No model or network required.")

    knowledge = store.create_task(
        title="从反馈到复现 · 导出问题排查 SOP", source_ids=ids[:3],
        purpose="让社区志愿者看懂用户来信，用合成数据复现导出差异，并明确何时转交人工。",
    )
    result = unpack(store, knowledge, "knowledge")
    invalid = deepcopy(result)
    invalid["cards"][0]["quote"] = "程序已经删除了两篇笔记。"
    try:
        store.preview_result(knowledge["id"], invalid)
    except ValueError as exc:
        if "not an exact segment substring" not in str(exc):
            raise
    else:
        raise RuntimeError("Evidence check failed to reject a fabricated quote.")
    print("2/4  Rejected a fabricated quote. See knowledge.md for the locked evidence.")

    reviewed = submit(store, knowledge, result)
    store.review_task(knowledge["id"], "approve", "演示用模拟审核，仅检查示例引文和导出流程。",
                      expected_version=reviewed["version"])
    manifest = store.export_task(knowledge["id"])
    print("3/4  Simulated review. Exported knowledge, SOP, Skill and Agent candidates to")
    print("     " + manifest["path"])

    project = store.create_task(
        title="导出前，让用户看清选择范围", source_ids=ids[1:],
        purpose="减少用户对导出条数的误解，先验证最小范围提示是否足够。",
        project={
            "mode": "plan", "audience": "用标签管理笔记的读书会成员",
            "keep": "沿用现有导出规则", "exclude": "不改动原始笔记，不接入外部服务",
            "acceptance": "筛选后能在写入前看到本次导出的范围，返回时不生成文件。",
            "references": [{"source_id": sid, "use": use} for sid, use in zip(
                ids[1:], ("核对用户原话", "对照两次导出结果", "区分提案和现有能力")
            )],
        },
    )
    submit(store, project, unpack(store, project, "project"))
    print("4/4  Left the project plan awaiting human review. No project tests executed.")
    (data / MARKER).touch(exist_ok=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / ".demo",
                        help="New directory for the isolated demo (default: .demo under the repo)")
    data = parser.parse_args().data.expanduser().absolute()
    try:
        build(data)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("Explore the demo at http://127.0.0.1:8796/#tasks after running:")
    print("  python3 server.py --data " + shlex.quote(str(data)) + " --port 8796")


if __name__ == "__main__":
    main()
