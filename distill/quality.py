"""Review prompts for a specific enterprise result and its frozen evidence."""
from collections import Counter, defaultdict
import re
import unicodedata

from . import capabilities


_QUESTIONS = {
    "R01": "换一位同事操作，哪一步最容易漏掉？交接时用什么凭据确认完成？",
    "R02": "哪一类看似相同的诉求应交给主管处理？请找一份实际工单对照。",
    "R03": "换一个主题，哪些表达仍像原作者？请用一段被退回的稿件说明边界。",
    "R04": "哪次出现了相同信号，执行人却做出相反选择？当时还看到了什么？",
    "R05": "制度的生效版本和授权岗位在哪里确认？遇到越权申请由谁接手？",
    "R06": "把统计口径和时间窗对齐后，哪些同期变化仍可能解释结果？",
    "R07": "换人、换团队或少一项资源之后，哪些做法可能失效？",
    "R08": "找两个相似但结论相反的案例，专家当时先核对了哪个差异？",
    "R09": "只看决策当时已有的信息，哪个备选方案最接近入选？放弃它的代价是什么？",
    "R10": "遇到同样现象但起因不同的异常，谁决定停止处置、升级或恢复？",
    "R11": "哪项岗位任务能复核这条判断？如果两位评审意见相反，谁来复查样本？",
    "R12": "有哪些用户原话或行为能推翻当前的动机解释？下一轮访谈怎么核验？",
    "R13": "请在正反例原图上圈出具体差异。换一张图，两位审核人能否独立指出同一区域？",
}
_MACHINE_METHODS = {"ocr", "asr_transcript"}
_UNFILLED = {"", "无", "暂无", "未知", "待定", "待补", "待核实", "待补充", "未提供", "不详", "todo", "n/a", "-"}
_NUMBER = re.compile(r"\d+(?:\.\d+)?%?")


def _compact(value):
    return "".join(unicodedata.normalize("NFKC", value).lower().split())


def _unfilled(value):
    return _compact(value).strip("。.") in _UNFILLED


def _numbers(text):
    # Preserve whitespace separating adjacent values in OCR rows and tables.
    return _NUMBER.findall(unicodedata.normalize("NFKC", text))


def _template_gaps(value, template, path=""):
    """Compare matching paths only. An exact word elsewhere may be real evidence."""
    if isinstance(template, dict):
        for key, field in template.items():
            if key not in {"evidence", "EVIDENCE", "example_refs"}:
                yield from _template_gaps(value[key], field, path + "." + key if path else key)
    elif isinstance(template, list):
        for entry in value:
            yield from _template_gaps(entry, template[0], path)
    elif value.strip() == template or _unfilled(value):
        yield path


def _source_coverage(task, assets, findings):
    sources = {s["id"]: s for s in task["sources"]}
    segments = {
        s["id"]: s for s in task["segments"]
        if sources[s["source_id"]]["source_version_id"] == s["extraction_version_id"]
    }
    segment_counts = Counter(s["source_id"] for s in segments.values())
    quotes = defaultdict(set)
    occurrences = Counter()
    invalid = 0
    # Specialised payload references are already included in each asset's evidence.
    # Counting them again would inflate both coverage and duplicate warnings.
    for asset in assets:
        for ref in asset["evidence"]:
            segment = segments.get(ref["segment_id"])
            if (not segment or segment["source_id"] != ref["source_id"]
                    or segment["extraction_version_id"] != ref["extraction_version_id"]
                    or not ref["quote"].strip() or ref["quote"] not in segment["text"]):
                invalid += 1
                continue
            normalized = _compact(ref["quote"])
            quotes[ref["source_id"]].add((ref["segment_id"], normalized))
            occurrences[normalized] += 1
    rows = [
        {"id": sid, "title": source["title"], "quotes": len(quotes[sid]),
         "segments": segment_counts[sid], "method": (source["source_version"] or {}).get("method")}
        for sid, source in sources.items()
    ]
    if invalid:
        findings.append(("warning", "存在无法回查的引用", f"{invalid} 条引文与锁定的来源、版本或片段不符，已从覆盖统计中排除。"))
    uncited = sum(not row["quotes"] for row in rows)
    if assets and uncited:
        findings.append(("warning", "部分资料未被能力资产引用",
                         f"{uncited} 份资料尚未引用。核对其中有没有例外或相反依据，确实无关时可在审核意见中说明。"))
    repeated = sum(n > 1 for n in occurrences.values())
    if repeated:
        findings.append(("info", "多处使用同一引文",
                         f"{repeated} 段相同文字被重复引用，请核对各项判断是否还需要独立案例。"))
    machine = sum(row["method"] in _MACHINE_METHODS for row in rows)
    if machine:
        findings.append(("info", "复核机器识别内容",
                         f"{machine} 份锁定资料来自 OCR 或语音转写。对照原图行列或音视频时间点，重点核对数字、单位和否定词。"))
    if any(row["method"] == "cleaned_summary" for row in rows):
        findings.append(("info", "来源包含整理摘要", "标注为整理摘要的材料须回到原件核对原话和前后条件。"))
    return rows


def _asset_checks(method, asset, rules):
    payload = asset["payload"]
    if method == "judgment":
        condition = (_compact(payload["WHEN"]), _compact(payload["IF"]))
        outcome = _compact(payload["THEN"])
        if condition in rules and rules[condition] != outcome:
            yield "相同触发条件有不同建议", "核对两条规则的适用范围、例外和优先级，再决定采用哪一条。"
        rules[condition] = outcome
        if condition[1] == outcome or condition[1] in {_compact(e) for e in payload["EXCEPT"]}:
            yield "判断条件需要区分", "触发条件与建议或例外相同，请写明发生什么情况、由谁做什么。"
        if all(_unfilled(e) or e.startswith(("待补", "待核实")) for e in payload["EXCEPT"]):
            yield "例外仍待补证", "补一条信号相同却不适用该规则的情境，说明何时停止或转人工。"
        numbers = set(_numbers(payload["IF"]))
        for ref in payload["EVIDENCE"]:
            numbers.difference_update(_numbers(ref["quote"]))
        if numbers:
            yield "判断条件中的数字待核对", "引文中未找到相同写法的 " + "、".join(sorted(numbers)) + "。请补充口径、换算或阈值出处。"
    elif method == "decision" and len({_compact(option["option"]) for option in payload["options"]}) < 2:
        yield "只记录了一个备选方案", "核对是否考虑过其他方案及其机会成本，缺资料时请记录待追问项。"
    elif method == "experience" and not payload["confounders"]:
        yield "迁移风险待核对", "请说明结果还可能受哪些偶然因素、资源或外部条件影响。"
    elif method == "failure" and not payload["verified_causes"]:
        yield "根因尚待核实", "当前只有疑似原因。请补充复现过程和复测记录。"
    elif method == "style" and not payload["negative_examples"]:
        yield "风格规则缺少反例", "请补一张不符合要求的图，指出具体区域、差异及修改方法。"
    elif method == "user_model":
        observed = payload["observed_behaviors"] + payload["customer_statements"]
        if not observed or set(observed).intersection(payload["hypothesized_motives"]):
            yield "用户观察与动机推测需要区分", "分别列出真实原话或行为、待验证的动机，以及其他可能解释。"
    elif method == "process":
        if any(_compact(step["action"]) == _compact(step["check"]) for step in payload["ordered_steps"]):
            yield "步骤缺少独立验收依据", "质检内容与动作相同，请改为接手人能检查的具体结果。"
    elif method == "knowledge" and len(payload["concepts"]) > 1 and not payload["relations"]:
        yield "多个概念尚未关联", "核对概念间的条件、先后或因果关系。若缺少依据，请保留为独立观察。"


def assess(task, result):
    """Return advisory findings only. Scoring and promotion are deliberately separate."""
    category = capabilities.category_by_id(task["capability_category"])
    assets = (result or {}).get("capability_assets", [])
    findings = []
    rows = _source_coverage(task, assets, findings)
    questions = [_QUESTIONS[category["id"]]]
    if assets and any(not row["quotes"] for row in rows):
        questions.append("未引用的资料里，哪一条证据最可能改变当前结论？")
    cards = (result or {}).get("cards", [])
    if cards and all(card["evidence_type"] == "inference" for card in cards):
        findings.append(("warning", "知识卡均标为推论", "请先标出可直接查证的来源陈述，再说明从原文到建议的推理依据。"))
    if any(card["evidence_type"] == "practice" for card in cards):
        findings.append(("info", "实践结论需要核验", "请核对执行人、时间、真实结果与对应凭据，区分资料中的案例和本次试用。"))
    rules = {}
    template = capabilities.extra_result_schema(category["id"])["capability_assets"][0]
    for index, asset in enumerate(assets, 1):
        prefix = f"第 {index} 项 · "
        gaps = sorted(set(_template_gaps(asset, template)))
        if gaps:
            findings.append(("warning", prefix + "仍有模板文字或待补项", "请核对 " + "、".join(gaps) + "，缺证据时说明具体缺口。"))
        for title, detail in _asset_checks(category["method"], asset, rules):
            findings.append(("warning", prefix + title, detail))
    return {
        "source_count": len(rows),
        "cited_source_count": sum(row["quotes"] > 0 for row in rows),
        "asset_count": len(assets),
        "findings": [{"level": level, "title": title, "detail": detail} for level, title, detail in findings],
        "sources": rows,
        "questions": questions,
    }
