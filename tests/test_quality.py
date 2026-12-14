"""Evidence coverage and review prompts must follow the pinned task version."""
import copy
import json
import tempfile
import unittest

from distill import Store, capabilities
from distill.quality import assess
from test_capabilities import evidence, judgment_result
from test_core import valid_result


class QualityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Store(directory.name)
        first = self.store.import_text("客服记录", "同一问题已交接仍未处理")
        second = self.store.import_text("处理规范", "原始工单缺失时提交主管人工确认")
        self.task = self.store.create_task(
            source_ids=[first["id"], second["id"]], purpose="售后升级", capability_category="R04"
        )
        self.result = judgment_result(self.task)

    def test_review_uses_only_asset_references_and_pinned_version(self):
        first, second = self.task["source_ids"]
        self.store.add_transcript(first, "后来追加的新证据", "ocr")
        task = self.store.get_task(self.task["id"])
        result = self.result
        # A knowledge card from the first source cannot fill the asset's coverage gap.
        asset = result["capability_assets"][0]
        asset["evidence"] = asset["payload"]["EVIDENCE"] = [evidence(task["segments"][1])]
        self.store.submit_result(task["id"], result)
        report = assess(task, result)
        self.assertEqual(report["source_count"], 2)
        self.assertEqual(report["cited_source_count"], 1)
        self.assertEqual([(r["id"], r["quotes"], r["segments"]) for r in report["sources"]],
                         [(first, 0, 1), (second, 1, 1)])
        self.assertNotEqual(report["sources"][0]["method"], "ocr")
        self.assertIn("未引用", report["questions"][1])
        ref = asset["evidence"][0]
        ref["extraction_version_id"] += 100
        report = assess(task, result)
        self.assertEqual(report["cited_source_count"], 0)
        self.assertIn("无法回查", report["findings"][0]["title"])

    def test_duplicate_references_and_conflicting_conditions(self):
        original = copy.deepcopy(self.result)
        report = assess(self.task, self.result)
        self.assertEqual([row["quotes"] for row in report["sources"]], [1, 1])
        self.assertEqual(report["findings"], [])
        self.assertEqual(original, self.result)
        second = copy.deepcopy(self.result["capability_assets"][0])
        second["payload"].update(THEN="暂不升级，继续观察", EXCEPT=["待补反例"])
        self.result["capability_assets"].append(second)
        report = assess(self.task, self.result)
        self.assertEqual(report["asset_count"], 2)
        self.assertEqual([row["quotes"] for row in report["sources"]], [1, 1])
        titles = [item["title"] for item in report["findings"]]
        self.assertIn("多处使用同一引文", titles)
        self.assertIn("第 2 项 · 相同触发条件有不同建议", titles)
        self.assertIn("第 2 项 · 例外仍待补证", titles)

    def test_placeholder_and_number_without_matching_quote(self):
        payload = self.result["capability_assets"][0]["payload"]
        payload.update(IF="单量超过２５％", BECAUSE="判断依据", ESCALATE="待核实")
        self.result["cards"][0]["evidence_type"] = "inference"
        findings = assess(self.task, self.result)["findings"]
        details = " ".join(row["detail"] for row in findings)
        self.assertIn("25%", details)
        self.assertIn("payload.ESCALATE", details)
        self.assertIn("payload.BECAUSE", details)
        self.assertIn("推论", findings[0]["title"])

    def test_pending_and_machine_evidence_without_result(self):
        pending = self.store.import_text("待补资料", "识别前文本")
        self.store.add_transcript(pending["id"], "转写标记", "asr_transcript")
        task = self.store.create_task(pending["id"], "回听", capability_category="R04")
        data = assess(task, None)
        self.assertEqual(data["asset_count"], 0)
        self.assertEqual(data["sources"][0]["method"], "asr_transcript")
        self.assertEqual(data["findings"][0]["level"], "info")
        self.assertNotIn("未被能力资产引用", str(data))
        task["sources"][0].update(source_version=None, source_version_id=None)
        task["segments"] = []
        self.assertEqual(assess(task, None)["sources"][0]["segments"], 0)

    def test_all_methods_detect_unedited_template_and_supply_specific_questions(self):
        questions = set()
        for item in capabilities.catalog()["categories"]:
            with self.subTest(code=item["id"]):
                task = dict(self.task, capability_category=item["id"])
                ref = evidence(task["segments"][0])
                template = json.dumps(capabilities.extra_result_schema(item["id"]))
                result = json.loads(template, object_hook=lambda obj: ref if set(obj) == set(ref) else obj)
                result.update(valid_result(task["segments"][0]))
                report = assess(task, result)
                self.assertTrue(any("模板文字" in row["title"] for row in report["findings"]))
                self.assertTrue(all(row["level"] in {"warning", "info"} for row in report["findings"]))
                questions.add(report["questions"][0])
        self.assertEqual(len(questions), 13)
