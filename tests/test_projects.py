"""Standalone project packet and validation tests with synthetic evidence."""
import copy
import unittest

from distill import projects


def sample_result(task):
    """A small offline response for integration tests. No execution is implied."""
    mode = task["project"]["mode"]
    evidence = []
    seen = set()
    for segment in task["segments"]:
        sid = segment["source_id"]
        if sid in seen:
            continue
        seen.add(sid)
        evidence.append({
            "id": f"E{len(evidence)+1:02}", "source_id": sid, "segment_id": segment["id"],
            "locator": segment["locator"], "quote": segment["text"].strip()[:120],
            "kind": "直接观察", "finding": "原资料描述了业务输入，尚缺实跑样本。",
        })
    result = {
        "schema_version": "project.v1", "mode": mode, "summary": "先核实工单进入复核环节的条件。",
        "evidence": evidence, "gaps": "缺少运行日志，需向负责人核对记录。",
        "recommendation": "先核对同一工单的入口与交付物，再决定是否需要改动。",
    }
    if mode in ("A", "C"):
        result.update(
            as_is="现有资料仅涉及工单输入，状态变化待核实。",
            components=[{"name": "受理入口", "role": "接收工单", "state": "证据不足",
                         "dependency": "核心，版本待确认", "evidence_ids": ["E01"]}],
            business_flow="flowchart TD\n  A[提交工单] --> B[去向待核实]",
            call_graph="graph LR\n  A[受理入口] -.-> B[调用断点]",
            nodes=[{"name": "受理", "actor": "客服", "target": "工单系统", "input": "工单",
                    "action": "提交", "output": "待核实", "failure": "未知", "next": "待交接",
                    "evidence_ids": ["E01"]}],
        )
    if mode != "A":
        result.update(
            target="客服提交工单后仅产生一条复核记录。",
            architecture="保留受理入口，用工单号去重并交主管复核。",
            reuse="先核对原系统的去重逻辑，避免重复建设。",
            costs="月成本为固定费用加任务量乘单次成本，单价待核。",
            risks="超时先核实工单状态，未确认前禁止重发。",
            roadmap="首轮验证 R01 与 T01，核实结果后决定是否扩展。",
            requirements=[{"id": "R01", "need": "防止重复复核", "decision": "按工单号去重",
                           "evidence_ids": ["E01"]}],
            tests=[{"id": "T01", "requirement_id": "R01", "scenario": "隔离环境重复提交同一工单",
                    "expected": "只产生一条复核记录", "status": "未执行"}],
        )
    if mode in ("B", "C"):
        result["task_spec"] = "获准后在隔离环境核查工单去重，按 T01 留存结果，不写正式库。"
    if mode == "C":
        result["rollback"] = "先备份受理配置。如复核丢失，恢复备份并复查原工单。"
    return result


def fixture(mode="plan"):
    return {
        "id": 7, "title": "售后工单", "purpose": "确认复核流程",
        "status": "WAITING_RESULT", "project": projects.validate_brief({"mode": mode}, [1, 2]),
        "sources": [{"id": 1, "title": "入口说明"}, {"id": 2, "title": "受理要求"}],
        "source_ids": [1, 2], "segments": [
            {"id": 11, "source_id": 1, "extraction_version_id": 24, "locator": "v1:chunk-1", "text": "先提交工单"},
            {"id": 13, "source_id": 2, "extraction_version_id": 25, "locator": "v1:chunk-1", "text": "核实重复受理"},
        ],
    }


class ProjectTests(unittest.TestCase):
    def test_blank_optional_brief_and_canonical_reference_order(self):
        brief = projects.validate_brief({"mode": "plan"}, [])
        self.assertEqual(brief["references"], [])
        self.assertEqual(brief["acceptance"], "")
        refs = [{"source_id": 2, "use": " 复核路径 "}, {"source_id": 1, "use": "入口"}]
        brief = projects.validate_brief({"mode": "A", "references": refs}, [1, 2])
        self.assertEqual(brief["references"], [{"source_id": 1, "use": "入口"}, {"source_id": 2, "use": "复核路径"}])

    def test_brief_requires_selected_source_and_rejects_unknown_or_oversized_values(self):
        for bad in (None, [], {}, {"mode": "a"}, {"mode": False}, {"mode": []}, {"mode": "B", "run": True},
                    {"mode": "plan", "keep": 3}, {"mode": "plan", "audience": "\x00"},
                    {"mode": "plan", "change": "字" * 4001}, {"mode": "plan", "references": {}}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                projects.validate_brief(bad, [1])
        ref = {"source_id": 1, "use": "正文"}
        for bad in ([ref, ref], [None], [{"source_id": True}], [{"source_id": 3}], [dict(ref, use="x" * 501)]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                projects.validate_brief({"mode": "A", "references": bad}, [1])

    def test_each_mode_has_a_matching_independent_packet_and_result(self):
        for mode in projects.MODE_LABELS:
            task = fixture(mode)
            packet = projects.packet_for(task)
            sample = sample_result(task)
            self.assertEqual(projects.validate_result(task, sample), sample)
            for marker in ("项目蒸馏", projects.MODE_LABELS[mode], "先提交工单", "核实重复受理", "project.v1"):
                self.assertIn(marker, packet)
            self.assertEqual("business_flow" in packet, mode in ("A", "C"))
            self.assertEqual("task_spec" in packet, mode in ("B", "C"))
            self.assertEqual("rollback" in packet, mode == "C")
            self.assertEqual("roadmap" in packet, mode != "A")
            self.assertNotIn('"cards"', packet)
            for key in sample:
                changed = dict(sample)
                del changed[key]
                with self.subTest(mode=mode, missing=key), self.assertRaises(ValueError):
                    projects.validate_result(task, changed)

    def test_wrong_evidence_cannot_pass(self):
        task = fixture()
        for field, value in (("source_id", 2), ("source_id", True), ("segment_id", 999),
                             ("locator", "其他位置"), ("quote", "先 提交工单"), ("quote", ""),
                             ("kind", "已发布"), ("id", "E02"), ("id", "E00"), ("finding", "  ")):
            result = sample_result(task)
            result["evidence"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                projects.validate_result(task, result)
        result = sample_result(task)
        result["evidence"].pop()
        with self.assertRaisesRegex(ValueError, "覆盖"):
            projects.validate_result(task, result)

    def test_requirement_and_case_references_must_be_bidirectional(self):
        task = fixture("B")
        result = sample_result(task)
        for group, key, value in (("requirements", "evidence_ids", ["E99"]),
                                  ("requirements", "evidence_ids", ["E01", "E01"]),
                                  ("tests", "requirement_id", "R02"), ("tests", "status", "通过"),
                                  ("tests", "id", "R01"), ("tests", "extra", "多余信息")):
            changed = copy.deepcopy(result)
            changed[group][0][key] = value
            with self.subTest(group=group, key=key), self.assertRaises(ValueError):
                projects.validate_result(task, changed)
        result["requirements"].append(dict(result["requirements"][0], id="R02"))
        with self.assertRaisesRegex(ValueError, "覆盖全部需求"):
            projects.validate_result(task, result)

    def test_brief_only_cannot_assert_an_implementation_or_run(self):
        task = dict(fixture("A"), brief_only=True)
        self.assertIn("仅有用户需求", projects.packet_for(task))
        result = sample_result(task)
        result["evidence"][0]["kind"] = "实现可证"
        with self.assertRaisesRegex(ValueError, "仅凭用户需求"):
            projects.validate_result(task, result)
        result = sample_result(task)
        result["components"][0]["state"] = "已实跑"
        with self.assertRaisesRegex(ValueError, "证据不足"):
            projects.validate_result(task, result)

    def test_static_or_inferred_evidence_does_not_prove_execution(self):
        task = fixture("C")
        result = sample_result(task)
        result["components"][0]["state"] = "已实跑"
        for kind in ("实现可证", "推断待验", "本项目设计"):
            result["evidence"][0]["kind"] = kind
            with self.assertRaisesRegex(ValueError, "实跑"):
                projects.validate_result(task, result)

    def test_reused_briefs_keep_their_evidence_boundary(self):
        task = dict(fixture("C"), brief_only=False)
        for source in task["sources"]:
            source["source_version"] = {"method": "project_brief"}
        packet = projects.packet_for(task)
        self.assertIn("来源 1、2 为项目简报", packet)
        self.assertIn("本次仅有用户需求", packet)
        result = sample_result(task)
        self.assertEqual(projects.validate_result(task, result), result)
        result["components"][0].update(state="已实跑", evidence_ids=["E01", "E02"])
        with self.assertRaisesRegex(ValueError, "证据不足"):
            projects.validate_result(task, result)

    def test_mixed_sources_validate_each_component_against_its_own_references(self):
        task = fixture("A")
        task["sources"][0]["source_version"] = {"method": "project_brief"}
        task["sources"][1]["source_version"] = {"method": "import_text"}
        packet = projects.packet_for(task)
        self.assertIn("来源 1 为项目简报", packet)
        self.assertNotIn("本次仅有用户需求", packet)
        result = sample_result(task)
        result["evidence"][0]["kind"] = "实现可证"
        with self.assertRaisesRegex(ValueError, "E01 引用项目简报"):
            projects.validate_result(task, result)
        result["evidence"][0]["kind"] = "直接观察"
        component = result["components"][0]
        component["state"] = "已接入，实跑待证"
        with self.assertRaisesRegex(ValueError, "证据不足"):
            projects.validate_result(task, result)
        component.update(state="已实跑", evidence_ids=["E01", "E02"])
        result["evidence"][1]["kind"] = "实现可证"
        with self.assertRaisesRegex(ValueError, "直接观察到的运行证据"):
            projects.validate_result(task, result)
        result["evidence"][1]["kind"] = "直接观察"
        self.assertEqual(projects.validate_result(task, result), result)

    def test_mode_scope_and_diagrams(self):
        task = fixture("A")
        result = sample_result(task)
        for change in ({"mode": "B"}, {"schema_version": "enterprise.v1"}, {"task_spec": "禁止"},
                       {"call_graph": "只是文字"}, {"business_flow": "flowchart TD"}, {"nodes": []}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                projects.validate_result(task, dict(result, **change))

    def test_packet_rejects_pending_input_and_includes_only_matching_review_notes(self):
        task = fixture()
        with self.assertRaises(ValueError):
            projects.packet_for(dict(task, status="WAITING_INPUT"))
        task["reviews"] = [{"version": 1, "note": "过期意见"}, {"version": 2, "note": "当前意见"}]
        task["result"] = {"version": 2, "status": "REJECTED", "result": sample_result(task)}
        packet = projects.packet_for(task)
        self.assertIn("当前意见", packet)
        self.assertNotIn("过期意见", packet)
        self.assertIn("旧稿与意见不得作为新证据", packet)
