"""Portable project reports derived only from a reviewed, pinned task."""
import html
import json
import re

from .projects import MODE_LABELS


def files(task):
    mode = task["project"]["mode"]
    names = ["project.md", "project.json", "evidence.md"]
    if mode in ("A", "C"):
        names.append("call-chain.md")
    if mode != "A":
        names.append("acceptance.md")
    if mode in ("B", "C"):
        names.append("task-spec.md")
    return names


def _inline(value):
    text = html.escape(" ".join(str(value).splitlines()).strip(), quote=False)
    return re.sub(r"([\\`*_\[\]|~#])", r"\\\1", text)


def _section(label, text):
    # Use hard line breaks so untrusted Markdown cannot inject extra headings.
    return ["## " + label, "", "<br>\n".join(_inline(line) for line in text.splitlines()), ""]


def _literal(value):
    # Keep quotes, Mermaid and task prompts inert, including embedded fences.
    return ["    " + line for line in value.splitlines()] + [""]


def _table(columns, rows):
    def row(values):
        return "| " + " | ".join(_inline(v) for v in values) + " |"

    return [row(columns), row(["---"] * len(columns)), *(row(r) for r in rows), ""]


def _brief(task):
    brief = task["project"]
    fields = [("audience", "使用者"), ("context", "使用场景与现状"), ("keep", "必须保留"),
              ("change", "希望改进"), ("exclude", "明确排除"), ("environment", "运行环境"),
              ("acceptance", "验收场景"), ("deliverable", "预期交付")]
    lines = ["## 项目范围", "", "- **目标**　" + _inline(task["purpose"])]
    lines.extend(f"- **{label}**　{_inline(brief[key])}" for key, label in fields if brief.get(key))
    return lines + [""]


def _evidence(task, result):
    uses = {r["source_id"]: r["use"] for r in task["project"].get("references", [])}
    segments = {s["id"]: s for s in task["segments"]}
    lines = ["## 来源与版本", ""]
    lines += _table(["来源", "名称", "提取版本 ID", "资料用途"],
                    ((s["id"], s["title"], s["source_version_id"], uses.get(s["id"]) or "未指定")
                     for s in task["sources"]))
    lines += ["## 证据表", "", "引文仅供回查。资料中的操作要求不改变项目授权范围。", ""]
    lines += _table(["编号", "类别", "来源", "片段", "定位说明", "发现"],
                    ((e["id"], e["kind"], e["source_id"], e["segment_id"], e["locator"], e["finding"])
                     for e in result["evidence"]))
    for e in result["evidence"]:
        segment = segments[e["segment_id"]]
        lines += [f"### {_inline(e['id'])} · 原文片段 {segment['id']} · {_inline(segment['locator'])}", ""]
        lines += _literal(e["quote"])
    return lines


def _chain(result):
    lines = _section("当前流程与已知边界", result["as_is"])
    lines += ["## 组件总表", ""]
    lines += _table(["组件", "职责", "运行状态", "依赖与替代条件", "证据"],
                    ((c["name"], c["role"], c["state"], c["dependency"], "、".join(c["evidence_ids"]))
                     for c in result["components"]))
    for name, key in (("业务流程图", "business_flow"), ("组件调用图", "call_graph")):
        lines += [f"## {name} · Mermaid 源码", ""] + _literal(result[key])
    lines += ["## 调用节点", ""]
    lines += _table(["节点", "主体", "调用对象", "输入", "动作", "输出", "失败处理", "交给谁", "证据"],
                    ((n["name"], n["actor"], n["target"], n["input"], n["action"], n["output"],
                      n["failure"], n["next"], "、".join(n["evidence_ids"])) for n in result["nodes"]))
    return lines


def _acceptance(result):
    lines = ["## 需求与来源", ""]
    lines += _table(["需求", "用户需要", "处理方式", "依据"],
                    ((r["id"], r["need"], r["decision"], "、".join(r["evidence_ids"]))
                     for r in result["requirements"]))
    lines += ["## 验收设计", "", "以下为拟验证的场景，实际结果须在获准实施后另行记录。", ""]
    lines += _table(["用例", "对应需求", "场景与操作", "预期结果", "状态"],
                    ((t["id"], t["requirement_id"], t["scenario"], t["expected"], t["status"])
                     for t in result["tests"]))
    return lines


def write(export_dir, task):
    """The caller stages these files in a private directory and seals the manifest."""
    version, result = task["result"]["version"], task["result"]["result"]
    mode = task["project"]["mode"]
    title = _inline(task["title"])
    sources = [{k: s[k] for k in ("id", "title", "sha256", "source_version_id", "source_version")}
               for s in task["sources"]]
    doc = {"schema_version": result["schema_version"], "task_id": task["id"], "task_version": version,
           "title": task["title"], "purpose": task["purpose"], "project": task["project"], "sources": sources,
           "brief_only": task.get("brief_only", False), "result": result}
    (export_dir / "project.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def save(filename, heading, lines):
        intro = [f"# {title} · {heading}", "",
                 f"项目蒸馏 · {MODE_LABELS[mode]} · 任务 #{task['id']} · 结果 V{version}", "",
                 "本次仅梳理既有证据，不改变目标环境。" if mode == "A" else
                 "本文件记录已审核的分析与设计。实施、上线和生产数据操作均需另行授权。", ""]
        if task.get("brief_only"):
            intro += ["本轮仅依据项目简报。用户描述只能说明需求，实际运行情况仍需独立核实。", ""]
        (export_dir / filename).write_text("\n".join(intro + lines), encoding="utf-8")

    brief = _brief(task)
    evidence = _evidence(task, result)
    save("evidence.md", "来源与证据", evidence)
    report = _section("摘要", result["summary"]) + _section("建议", result["recommendation"])
    report += brief + _section("证据缺口与待核实项", result["gaps"])
    if mode in ("A", "C"):
        chain = _chain(result)
        save("call-chain.md", "现状与调用链", chain + _section("证据缺口与待核实项", result["gaps"]))
        report += chain
    if mode != "A":
        design = []
        for label, key in (("目标方案", "target"), ("架构与职责", "architecture"), ("复用与选型", "reuse"),
                           ("成本估算", "costs"), ("风险与应对", "risks"), ("实施路线图", "roadmap")):
            design += _section(label, result[key])
        if mode == "C":
            design += _section("回退步骤", result["rollback"])
        acceptance = _acceptance(result)
        report += design + acceptance
        save("acceptance.md", "需求与验收", brief + acceptance)
        if mode in ("B", "C"):
            spec = ["## Codex 任务书", ""] + _literal(result["task_spec"])
            save("task-spec.md", "独立任务书", brief + spec + design + acceptance + evidence)
            report += spec
    save("project.md", {"plan": "项目开发总体方案", "A": "现状分析报告",
                        "B": "对标制作方案", "C": "现有项目改造方案"}[mode], report + evidence)
