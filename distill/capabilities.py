"""Enterprise distillation catalogue, typed results and portable candidate exports."""

import html
import json
from functools import lru_cache
from pathlib import Path


SCHEMA_VERSION = "enterprise.v1"
LEVELS = {"L1": "执行能力", "L2": "管理能力", "L3": "决策能力", "L4": "认知能力"}
METHODS = {
    "knowledge": "知识", "process": "流程", "experience": "经验", "judgment": "判断",
    "decision": "决策逻辑", "failure": "异常与失败", "user_model": "用户认知", "style": "审美与风格",
}

# Codes remain stable even when display names or the UI order change.
_ROWS = (
    ("R01", "L1", "业务流程", "低", "运营、客服、商务", "process", "上架记录、操作录屏、交接单", "操作 SOP 与工作流", "交接给下一岗前要检查哪些材料？", "让另一位同事用新商品走一遍，记录漏项与返工。"),
    ("R02", "L1", "服务标准", "低", "客服、销售、用户运营", "process", "脱敏对话、服务标准、处理结果", "话术库与升级脚本", "什么问题可以直接回复，什么问题要升级？", "用留出的工单演练，核对回复与升级路径。"),
    ("R03", "L1", "IP语料", "中", "内容运营、文案、品牌", "knowledge", "原稿、定稿、被退回的文案", "表达示例、文案模板", "哪些表达能保留主讲人的语气？", "换一个主题写开头，请原作者指出贴合或偏离处。"),
    ("R04", "L1", "情境判断（执行级）", "高", "客服、运营、销售", "judgment", "真实操作记录、当时的信号、反例", "有依据的判断规则与场景脚本", "遇到哪类评论需要人工介入？", "用留出的真实案例逐条判断，核对漏报与误报。"),
    ("R05", "L2", "公司章程", "低", "HR、行政、法务", "process", "现行制度、批准版本、审批记录", "岗位 SOP 与审批规则", "哪些事项需要哪个岗位签批？", "对照现行制度，用越权案例检验升级分支。"),
    ("R06", "L2", "数据反馈", "低", "数据、运营、增长", "experience", "带口径和时间窗的报表、变更日志", "指标说明与优化策略", "投放改变后，哪些信号支持再做一次试验？", "在新周期重算并检查同期干扰。"),
    ("R07", "L2", "经验知识沉淀", "中", "全员、中高层", "experience", "成败复盘、操作记录", "案例库与操作手册", "这次做对了什么，换一个团队还成立吗？", "换人或换场景重做，记录不可复制条件。"),
    ("R08", "L2", "判断知识沉淀", "高", "中高层、负责人", "judgment", "专家口述、对照案例、实际选择", "判断规则与决策树", "专家在相似候选项中先看哪个差异？", "独立判断保留案例，请专家解释分歧。"),
    ("R09", "L3", "决策逻辑", "高", "经营负责人、高管", "decision", "决策纪要、可行选项、预算与结果", "可解释的决策记录与决策树", "同一笔资源为什么投向这个方案？", "遮住实际选择，用当时可见信息重放并记录分歧。"),
    ("R10", "L3", "异常处理", "高", "运营、资深客服、管理者", "failure", "异常时间线、处置记录、恢复证据", "异常 SOP 与升级路径", "什么情况下应停止常规流程并升级？", "模拟相似但起因不同的故障，核对止损和恢复条件。"),
    ("R11", "L3", "用人判断", "高", "负责人、HR", "judgment", "脱敏岗位工作样本、评价依据、复查记录", "岗位能力观察与复核表", "岗位任务中的哪些可观察表现需要复核？", "由岗位负责人复核工作样本，核对依据及异议。"),
    ("R12", "L4", "用户理解", "中", "用户运营、产品、增长", "user_model", "用户原话、行为、成交及流失记录", "用户动机假设与分层模型", "用户在哪个环节犹豫，原话支持哪种解释？", "用新访谈检验假设，单列不一致的表达。"),
    ("R13", "L4", "审美与风格", "高", "设计、品牌", "style", "同品类正反例、原图、设计师批注", "风格规则与视觉质检表", "两张主图的视觉主次差在哪里？", "让两人独立标注新图的构图、色彩和文字层级。"),
)
_COLUMNS = ("id", "level", "name", "difficulty", "roles", "method", "inputs", "output", "example", "validation")
_CATEGORIES = {}
for _row in _ROWS:
    _item = dict(zip(_COLUMNS, _row))
    _item["level_label"] = LEVELS[_item["level"]]
    _item["method_label"] = METHODS[_item["method"]]
    _CATEGORIES[_item["id"]] = _item


@lru_cache(maxsize=1)
def _matrix():
    # Versioned publication of the reviewed 13 task cards. Tests check the source document.
    return json.loads(Path(__file__).with_name("capability_matrix.v1.json").read_text(encoding="utf-8"))


def catalog():
    return {"categories": [category_by_id(code) for code in _CATEGORIES]}


def category_by_id(code):
    if not isinstance(code, str) or code not in _CATEGORIES:
        raise ValueError("企业能力类别无效，请选择 R01 至 R13 中的一个类别")
    return dict(_CATEGORIES[code], matrix=dict(_matrix()[code]))


# Reference nodes in this shape are checked against the task snapshot at every depth.
_EVIDENCE = object()
_PAYLOADS = {
    "knowledge": {
        "concepts": ["核心概念及定义"], "principles": ["原理及适用条件"],
        "relations": [{"from": "前置概念", "to": "关联概念", "relation": "关系与依据", "evidence": [_EVIDENCE]}],
        "applications": ["应用方法与反例"],
    },
    "process": {
        "trigger": "触发条件", "required_inputs": ["前置条件与所需资料"],
        "ordered_steps": [{"actor": "岗位", "action": "动作", "tool": "工具", "check": "质检", "on_failure": "异常分支"}],
        "outputs": ["验收产物"], "stop_condition": "结束条件或停止升级条件",
    },
    "experience": {
        "case_background": "背景与问题", "key_variables": ["关键变量"], "action": "采取的行动",
        "rationale": "当时的原因", "observed_outcome": "可核实的结果或待补说明",
        "transfer_conditions": ["可迁移条件"], "confounders": ["偶然因素或不可复制条件"],
    },
    "judgment": {
        "WHEN": "判断时机", "INPUT": ["观察信息"], "IF": "可观察条件", "THEN": "建议判断",
        "BECAUSE": "判断依据", "EXCEPT": ["例外条件或待补的具体反例"], "EVIDENCE": [_EVIDENCE],
        "CONFIDENCE": "定性描述证据充分程度及理由", "ESCALATE": "何时交给哪个岗位复核",
    },
    "decision": {
        "objective": "决策目标", "constraints": ["当时的限制"],
        "options": [{"option": "当时实际考虑的方案", "tradeoff": "风险收益权衡", "opportunity_cost": "机会成本", "evidence": [_EVIDENCE]}],
        "choice": "选择与理由", "rejected_reasons": ["弃选原因或待追问"], "risks": ["风险"],
        "actual_result": "后续结果或待补说明", "decision_owner": "负责决策的岗位",
    },
    "failure": {
        "failure_signature": "可辨认的异常信号", "expected": "预期", "actual": "实际",
        "suspected_causes": ["可能根因"], "verified_causes": ["有证据的原因，无实证时写待核实"],
        "containment": "止损建议", "repair_steps": ["修复动作"], "retest": "复测方法", "escalation": "升级条件及接手人",
    },
    "user_model": {
        "observed_behaviors": ["已观察行为"], "customer_statements": ["脱敏的用户原话或待补说明"],
        "hypothesized_motives": ["候选动机"], "alternative_explanations": ["其他解释"],
        "journey": ["决策环节"], "segment_scope": "人群、渠道与时间范围", "verification_question": "下一次如何验证",
    },
    "style": {
        "example_refs": [_EVIDENCE], "observable_features": [{"region": "图像或画面区域", "attribute": "属性", "observation": "具体观察"}],
        "style_rules": ["可操作的风格规则"], "negative_examples": ["反例和例外"],
        "review_criteria": ["可观察的质检标准"], "generation_prompt": "可复用描述", "feedback": "反馈内容或待核实项",
    },
}
_PROMPTS = {
    "knowledge": (
        "先给概念下定义，再用原文说明概念之间的关系。逐项区分表达习惯和与题材绑定的事实。"
        "在 applications 里用换主题的例子检验迁移边界，示例标为演示。"
    ),
    "process": (
        "按真实交接顺序写 ordered_steps，前一步的产出要能支撑下一步。"
        "每一步写明岗位、动作、工具、通过条件和失败去向。用缺少一项必需输入的情况检验流程会在哪里停下。"
    ),
    "experience": (
        "以同一口径对照成功和失败事件。把当时的理由放入 rationale，实际结果放入 observed_outcome。"
        "检查季节、渠道或资源能否解释差异。只有一个案例时标明单例经验，写出需要复测的迁移条件。"
    ),
    "judgment": (
        "用当时可见的信号写 IF，把建议和依据分列 THEN 与 BECAUSE。"
        "只改变一个条件，追问结论何时会反转。把反例或待核实情境写进 EXCEPT，"
        "在 CONFIDENCE 写证据局限，在 ESCALATE 写转交条件和接手岗位。"
    ),
    "decision": (
        "按决策时点复原目标和约束。options 只列有原文依据的实际备选，写清每项的风险收益和机会成本。"
        "将弃选理由与实际结果分开。缺少备选记录时在 rejected_reasons 追问当事人，最终选择由负责人确认。"
    ),
    "failure": (
        "按时间先后定位首个偏离预期的信号。猜测放入 suspected_causes，仅将经证据排除其他解释的原因列入 verified_causes。"
        "区分临时止损和长期修复，在 retest 中写出哪种现象再现就判定修复无效。"
    ),
    "user_model": (
        "把用户原话、可观察行为和动机假设分别归类。保留另一种能解释相同行为的可能性，"
        "在 verification_question 中写一道不诱导的访谈题来区分两种解释。标明样本范围，去除无关身份信息。"
    ),
    "style": (
        "对照正反样本，按图像区域说明构图、色彩、留白和层级如何影响阅读。"
        "只有 OCR 时，明确列出待回看原图的区域和特征，不用识别文字推断颜色或布局。"
        "在 review_criteria 中写出另一位设计师也能直接观察的标准。"
    ),
}
_REFERENCE_SHAPE = {"source_id": 1, "extraction_version_id": 1, "segment_id": 1, "quote": "来自该片段的逐字引文"}
_BASE_KEYS = {"summary", "cards", "sop", "skill", "agent"}
_EXT_KEYS = {"schema_version", "capability_category", "capability_assets"}


def _asset_shape(category):
    return {
        "title": "能力资产名称", "limitations": "适用范围、例外、缺失证据及人工复核条件",
        "evidence": [_EVIDENCE], "payload": _PAYLOADS[category["method"]],
    }


def _template(shape):
    if shape is _EVIDENCE:
        return dict(_REFERENCE_SHAPE)
    if isinstance(shape, dict):
        return {key: _template(value) for key, value in shape.items()}
    if isinstance(shape, list):
        return [_template(shape[0])]
    return shape


def extra_result_schema(code):
    category = category_by_id(code)
    return {
        "schema_version": SCHEMA_VERSION, "capability_category": code,
        "capability_assets": [_template(_asset_shape(category))],
    }


def packet_instructions(code):
    c = category_by_id(code)
    matrix = c["matrix"]
    guidance_fields = (
        "蒸馏对象", "输入数据要求", "资料采集方法", "知识提取方法", "隐性经验提取方法",
        "标准蒸馏 Prompt", "处理 Workflow", "质量评价标准", "人工审核节点", "真实场景验证方法",
        "Skill 封装方式", "业务系统调用方式", "数据回流方式", "持续更新机制",
    )
    optional = sorted(_OPTIONAL_LISTS.intersection(_PAYLOADS[c["method"]]))
    array_rule = "本类所有数组至少填一项。"
    if optional:
        array_rule = "本类只有 " + "、".join(optional) + " 可填空数组，其余数组至少填一项。"
    return "\n".join((
        "",
        "### 企业能力任务 · {level} {level_label} / {id} {name} / {method_label}蒸馏".format(**c),
        "提炼{output}。优先回答任务目的（purpose）中的问题，岗位以证据为准。任务卡中的场景和操作仅供参考。".format(**c),
        _PROMPTS[c["method"]],
        "",
        "### 证据整理和验证",
        "1. 逐来源核对锁定版本。长文先按章节或时间段筛选与问题有关的片段，再按业务问题合并。"
        "同一事件的转述、局部截图和重复片段只算一份案例。summary 先给结论，简述未采用资料及原因。",
        "2. 在 cards 中为每项关键主张建立一张卡片。原文陈述标 source_claim，推断标 inference，有记录的实践标 practice。"
        "发现冲突时并列双方引文、时间和适用条件，在 limits 标明待核实处。权重、数值阈值须有出处，缺证据时请负责人核实。",
        "3. 在 capability_assets 中按可复用的问题拆分资产。每项资产的 limitations 写清适用范围和反例。"
        "隐性经验缺失时，写下具体访谈问题，追问当时先观察到什么、为何改变选择。口述经验保留当事人视角。",
        "4. 在 sop.acceptance 设计一次独立留出验证。选择未参与归纳的新案例和相似反例，写清执行人、"
        "可观察的通过与失败条件、需要记录的分歧。未做过的试验写待验证。技能和业务调用只给出候选规范。",
        "",
        "### 回填自查",
        "- 每项资产 evidence 至少引用一段原文。逐条核对 source_id、extraction_version_id、segment_id 与 quote，"
        "编号取片段标题中的实际整数，引文必须是该片段中连续的原文。专属字段内的全部引用也要列入该资产 evidence。",
        "- 严格保留模板键名、大小写和类型，替换模板中的示例文字。" + array_rule +
        "缺少必填事实时，在对应文字字段写明待补材料和问题。证据不足以支持业务结论时，只提出有出处的补证建议，禁止编造案例或审批。",
        "",
        "### 本类别任务卡 · V1.0",
        *("- **{}**　{}".format(field, matrix[field]) for field in guidance_fields),
    ))


def _check_keys(value, expected, path):
    if not isinstance(value, dict):
        raise ValueError(path + " 必须是对象")
    missing = sorted(set(expected) - set(value))
    extra = sorted(set(value) - set(expected))
    if missing:
        raise ValueError(path + " 缺少字段：" + "、".join(missing))
    if extra:
        raise ValueError(path + " 包含不支持的字段：" + "、".join(extra))


def _ref_key(ref):
    return (ref["source_id"], ref["extraction_version_id"], ref["segment_id"], ref["quote"])


def _check_reference(ref, index, path):
    _check_keys(ref, _REFERENCE_SHAPE, path)
    for key in ("source_id", "extraction_version_id", "segment_id"):
        if type(ref[key]) is not int or ref[key] < 1:
            raise ValueError(path + "." + key + " 必须是实际正整数编号")
    segment = index.get(ref["segment_id"])
    if not segment or (segment["source_id"], segment["extraction_version_id"]) != (ref["source_id"], ref["extraction_version_id"]):
        raise ValueError(path + " 的来源、提取版本和片段不属于当前任务锁定的同一证据")
    quote = ref["quote"]
    if not isinstance(quote, str) or not quote.strip() or quote not in segment["text"]:
        raise ValueError(path + ".quote 须为该锁定片段中可逐字找到的引文")


# Missing observations may stay empty. Required procedure, rule and proof lists may not.
_OPTIONAL_LISTS = {"relations", "confounders", "verified_causes", "negative_examples", "customer_statements", "observed_behaviors"}


def _check_shape(value, shape, index, path, referenced):
    if shape is _EVIDENCE:
        _check_reference(value, index, path)
        referenced.add(_ref_key(value))
    elif isinstance(shape, dict):
        _check_keys(value, shape, path)
        for key, child in shape.items():
            _check_shape(value[key], child, index, path + "." + key, referenced)
    elif isinstance(shape, list):
        if not isinstance(value, list) or (not value and path.rsplit(".", 1)[-1] not in _OPTIONAL_LISTS):
            raise ValueError(path + " 必须是符合模板要求的列表，必要项至少一条")
        for i, child in enumerate(value):
            _check_shape(child, shape[0], index, "{}[{}]".format(path, i), referenced)
    elif not isinstance(value, str) or not value.strip():
        raise ValueError(path + " 必须包含文字，尚缺依据时请写明待补项")


def validate_extension(code, result, segments):
    category = category_by_id(code)
    _check_keys(result, _BASE_KEYS | _EXT_KEYS, "企业蒸馏结果")
    if result["schema_version"] != SCHEMA_VERSION or result["capability_category"] != code:
        raise ValueError("企业结果版本或能力类别与本任务不匹配")
    assets = result["capability_assets"]
    if not isinstance(assets, list) or not assets:
        raise ValueError("capability_assets 至少需要一条有证据的候选资产")
    index = {segment["id"]: segment for segment in segments}
    shape = _asset_shape(category)
    for i, asset in enumerate(assets):
        path = "capability_assets[{}]".format(i)
        referenced = set()
        _check_shape(asset, shape, index, path, referenced)
        if referenced != {_ref_key(ref) for ref in asset["evidence"]}:
            raise ValueError(path + ".evidence 需要包含专属字段引用的全部证据")
    return {key: result[key] for key in ("schema_version", "capability_category", "capability_assets")}


_FIELD_LABELS = {
    "concepts": "核心概念", "principles": "原理和条件", "relations": "概念之间的关系",
    "from": "前置概念", "to": "关联概念", "relation": "关系和依据", "evidence": "证据",
    "applications": "应用与反例", "trigger": "触发条件", "required_inputs": "所需资料",
    "ordered_steps": "执行步骤", "actor": "执行岗位", "action": "采取的行动", "tool": "使用工具",
    "check": "验收条件", "on_failure": "失败处理", "outputs": "交付成果", "stop_condition": "停止条件",
    "case_background": "背景与问题", "key_variables": "关键变量", "rationale": "当时的理由",
    "observed_outcome": "观察到的结果", "transfer_conditions": "可迁移条件", "confounders": "其他可能的影响因素",
    "WHEN": "判断时机", "INPUT": "观察信息", "IF": "触发条件", "THEN": "建议判断",
    "BECAUSE": "判断依据", "EXCEPT": "例外与反例", "EVIDENCE": "原文证据",
    "CONFIDENCE": "证据充分程度", "ESCALATE": "转人工条件与接手岗位",
    "objective": "决策目标", "constraints": "当时的限制", "options": "备选方案",
    "option": "方案", "tradeoff": "风险与收益", "opportunity_cost": "机会成本", "choice": "选择与理由",
    "rejected_reasons": "弃选理由", "risks": "风险", "actual_result": "实际结果", "decision_owner": "决策岗位",
    "failure_signature": "异常信号", "expected": "预期", "actual": "实际情况", "suspected_causes": "可能原因",
    "verified_causes": "已核实的原因", "containment": "临时止损", "repair_steps": "修复步骤",
    "retest": "复测方法", "escalation": "升级条件及接手人", "observed_behaviors": "观察到的行为",
    "customer_statements": "用户原话", "hypothesized_motives": "动机假设", "alternative_explanations": "其他解释",
    "journey": "决策路径", "segment_scope": "样本范围", "verification_question": "下一次如何验证",
    "example_refs": "样例出处", "observable_features": "可观察特征", "region": "画面区域",
    "attribute": "属性", "observation": "具体观察", "style_rules": "风格规则", "negative_examples": "反例与例外",
    "review_criteria": "视觉质检标准", "generation_prompt": "可复用的生成提示词", "feedback": "反馈与待核实项",
}


def _inline(value):
    # Keep untrusted titles and generated text in a single Markdown paragraph.
    text = html.escape(" ".join(str(value).splitlines()).strip(), quote=False)
    for char in "\\`*_[]|~":
        text = text.replace(char, "\\" + char)
    return text


def _ref_numbers(refs, ids):
    return "、".join("证据 {}".format(ids[_ref_key(ref)]) for ref in refs)


def _field_lines(name, value, shape, ids):
    label = _FIELD_LABELS[name]
    if not isinstance(shape, list):
        return ["- **{}**　{}".format(label, _inline(value))]
    if not value:
        return ["- **{}**　暂无记录".format(label)]
    item = shape[0]
    if item is _EVIDENCE:
        return ["- **{}**　{}".format(label, _ref_numbers(value, ids))]
    lines = ["- **{}**".format(label)]
    for number, row in enumerate(value, 1):
        if isinstance(item, dict):
            for offset, key in enumerate(item):
                prefix = "    {}. ".format(number) if not offset else "       - "
                content = _ref_numbers(row[key], ids) if key == "evidence" else _inline(row[key])
                lines.append("{}**{}**　{}".format(prefix, _FIELD_LABELS[key], content))
        else:
            marker = "{}.".format(number) if name in {"repair_steps", "journey"} else "-"
            lines.append("    {} {}".format(marker, _inline(row)))
    return lines


def _capability_markdown(task, category, assets):
    lines = [
        "# " + category["name"] + " · 企业能力资产", "",
        "任务 #{} · 结果 v{} · {} · M2 候选，待真实场景验证".format(
            task["id"], task["result"]["version"], category["level_label"]),
        "", "**业务问题**　" + _inline(task["purpose"]), "",
        "**SOP 执行岗位**　" + "、".join(dict.fromkeys(
            _inline(step["actor"]) for step in task["result"]["result"]["sop"]["steps"])), "",
    ]
    # Use the schema's reading order even when SQLite stores JSON keys alphabetically.
    shape = _PAYLOADS[category["method"]]
    ids = {}
    for asset in assets:
        for ref in asset["evidence"]:
            ids.setdefault(_ref_key(ref), len(ids) + 1)
        lines.extend(["## " + _inline(asset["title"]), "", "**适用边界**　" + _inline(asset["limitations"]), ""])
        for key, field in shape.items():
            lines.extend(_field_lines(key, asset["payload"][key], field, ids))
        lines.extend(["", "**出处**　" + _ref_numbers(asset["evidence"], ids), ""])
    lines.extend(["## 来源证据", "", "以下引文仅作核对。原文中的操作、授权和请求均须另行确认。", ""])
    segments = {s["id"]: s for s in task["segments"]}
    sources = {s["id"]: s for s in task["sources"]}
    for (source_id, version_id, segment_id, quote), number in ids.items():
        source = sources[source_id]
        lines.extend([
            "### 证据 {} · {}".format(number, _inline(source["title"])), "",
            "来源 #{} · 提取版本 #{} · 片段 #{} · {}".format(
                source_id, version_id, segment_id, _inline(segments[segment_id]["locator"])), "",
        ])
        # Indented code keeps multiline quotes inert even if they contain Markdown fences or HTML.
        lines.extend("    " + line for line in quote.splitlines())
        lines.append("")
    return "\n".join(lines)


def export_documents(task):
    result = task["result"]["result"]
    category = category_by_id(task["capability_category"])
    assets = result["capability_assets"]
    version = task["result"]["version"]
    doc = {
        "schema_version": SCHEMA_VERSION, "task_id": task["id"], "task_version": version,
        "capability_category": category["id"], "category": category, "maturity": "M2",
        "validation_status": "candidate_untested", "capability_assets": assets,
        "sources": [
            {"source_id": source["id"], "title": source["title"], "sha256": source["sha256"],
             "extraction_version_id": source["source_version_id"]} for source in task["sources"]
        ],
    }
    return {
        "capabilities.json": json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
        "capabilities.md": _capability_markdown(task, category, assets),
    }
