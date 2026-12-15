"""Offline preview of an unedited DistillDesk Markdown packet and JSON candidate."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from distill import Store, handoff  # noqa: E402


def decode(text):
    value = json.loads(text, object_pairs_hook=handoff._unique_keys)
    json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if not isinstance(value, dict):
        raise ValueError("需要完整的 JSON 对象")
    return value


def block(text, label):
    _, marker, body = text.partition("\n## " + label + "\n")
    if not marker:
        raise ValueError("缺少任务包段落 " + label)
    raw = body.split("\n```json\n", 1)[1].split("\n```\n", 1)[0]
    return decode(raw)


def parse_packet(packet):
    """Read only the exported format. Reject ambiguous fences rather than guessing."""
    project = packet.startswith("# 项目蒸馏任务包 · ")
    if not project and not packet.startswith("# Knowledge Distillation Task Packet\n"):
        raise ValueError("请提供 DistillDesk 原始 Markdown 任务包")
    marker = "锁定证据" if project else "Pinned Evidence"
    header, sep, body = packet.partition(f"\n## {marker}\n\n### Segment ")
    if not sep or not body.rstrip("\n").endswith("\n```"):
        raise ValueError("任务包缺少锁定证据或已被截断")
    task = block(header, "项目简报与来源清单" if project else "Task")
    schema = block(header, "项目结果 JSON 模板" if project else "Required Result JSON Schema")
    category = schema.get("capability_category")
    if project and task["project"]["mode"] != schema["mode"]:
        raise ValueError("项目模板与任务模式不一致")
    sources = {s["id"]: s for s in task["sources"]}
    segments = []
    for section in body.rstrip("\n").removesuffix("\n```").split("\n```\n\n### Segment "):
        heading, raw = section.split("\n\n```json\n" if project else "\n\n```text\n", 1)
        if project:
            seg = decode(raw)
            seg["id"] = seg.pop("segment_id")
            if heading != f"{seg['id']} · Source {seg['source_id']}":
                raise ValueError("项目片段标题与内容不一致")
        else:
            match = re.fullmatch(r"([0-9]+) \((.*?)\) — Source ([0-9]+): (.*)", heading)
            if not match:
                raise ValueError("片段标题格式不明，请在工作台预检")
            number, locator, sid, title = match.groups()
            src = sources[int(sid)]
            version = src["source_version_id"]
            suffix = f" · extraction_version_id={version}" if category else ""
            if title != src["title"] + suffix:
                raise ValueError("来源标题或版本与清单不一致")
            seg = dict(id=int(number), source_id=int(sid), locator=locator,
                       extraction_version_id=version, text=raw)
        if seg["extraction_version_id"] != sources[seg["source_id"]]["source_version_id"]:
            raise ValueError("证据版本不一致")
        segments.append(seg)
    if (len({s["id"] for s in segments}) != len(segments)
            or {s["source_id"] for s in segments} != set(sources)
            or not project and (task["pinned_segment_count"] != len(segments)
                                or task["source_text_length"] != sum(len(s["text"]) for s in segments))):
        raise ValueError("片段数量、原文长度或来源异常，请用工作台核对原始证据")
    # The export does not contain live review state. These two synthetic values
    # let the read-only preview run and are never reported as real state.
    task.update(segments=segments, capability_category=category, source_ids=list(sources),
                status="WAITING_RESULT", version=0)
    return task


class OfflinePreview(Store):
    """Provide the preview method with in-memory evidence and no database."""

    def __init__(self, packet):
        self.task = parse_packet(packet)

    def get_task(self, task_id):
        if task_id != self.task["task_id"]:
            raise ValueError("任务编号不一致")
        return self.task

    def check(self, result):
        return self.preview_result(self.task["task_id"], result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    try:
        if args.result.stat().st_size > handoff.MAX_RESULT_BYTES:
            raise ValueError("结果文件超过 8 MiB")
        packet = args.packet.read_bytes().decode("utf-8-sig")
        preview = OfflinePreview(packet).check(decode(args.result.read_bytes().decode("utf-8-sig")))
    except (KeyError, AttributeError, IndexError, TypeError, RecursionError):
        parser.error("无法解析任务包或结果结构，请使用原始导出文件")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print("OK · 格式和引文通过离线预检。请在工作台核对当前版本与结论，尚未提交或审核。")
    for finding in (preview["quality"] or {}).get("findings", []):
        print(f"[{finding['level']}] {finding['title']}")


if __name__ == "__main__":
    main()
