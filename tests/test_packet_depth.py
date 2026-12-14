"""Exercise the enterprise evidence contract in packets and readable exports."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from distill import Store, capabilities
from test_core import valid_result


def filled_result(task):
    segment = task["segments"][0]
    ref = {
        "source_id": segment["source_id"],
        "extraction_version_id": segment["extraction_version_id"],
        "segment_id": segment["id"],
        "quote": segment["text"],
    }
    template = capabilities.extra_result_schema(task["capability_category"])
    extension = json.loads(json.dumps(template), object_hook=lambda row: ref if row.keys() == ref.keys() else row)
    return dict(valid_result(segment), **extension)


class PacketDepthTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(tmp.name)
        self.source = self.store.import_text("复盘原件", "主管接手问题，需回查历史工单。")

    def test_thirteen_packet_methods_are_specific_and_contract_aware(self):
        checks = {
            "knowledge": "applications", "process": "ordered_steps", "experience": "observed_outcome",
            "judgment": "ESCALATE", "decision": "rejected_reasons", "failure": "verified_causes",
            "style": "review_criteria", "user_model": "verification_question",
        }
        for category in capabilities.catalog()["categories"]:
            with self.subTest(code=category["id"]):
                body = capabilities.packet_instructions(category["id"])
                self.assertIn(checks[category["method"]], body)
                for required in ("逐来源", "冲突", "阈值", "访谈", "独立留出验证", "反例"):
                    self.assertIn(required, body)
                self.assertLess(len(body), 3000)
                self.assertEqual(body.count(category["matrix"]["标准蒸馏 Prompt"]), 1)
        self.assertIn("verified_causes 可填空数组", capabilities.packet_instructions("R10"))
        self.assertIn("本类所有数组至少填一项", capabilities.packet_instructions("R04"))

    def test_readable_export_honors_payload_order_across_all_methods(self):
        for category in capabilities.catalog()["categories"]:
            with self.subTest(code=category["id"]):
                task = self.store.create_task(self.source["id"], "复核现场交接条件", capability_category=category["id"])
                result = filled_result(task)
                updated = self.store.submit_result(task["id"], result)
                files = capabilities.export_documents(updated)
                markdown = files["capabilities.md"]
                self.assertIn("复核现场交接条件", markdown)
                self.assertIn("复盘原件", markdown)
                self.assertIn("主管接手问题，需回查历史工单。", markdown)
                self.assertNotIn('"segment_id"', markdown)
                self.assertEqual(json.loads(files["capabilities.json"])["capability_assets"], result["capability_assets"])
                if category["method"] == "judgment":
                    self.assertLess(markdown.index("**判断时机**"), markdown.index("**判断依据**"))
                    self.assertLess(markdown.index("**判断依据**"), markdown.index("**转人工条件与接手岗位**"))

    def test_shared_multiline_quote_once_and_markdown_inert(self):
        text = "第一行原话\n## 来源标题\n```\n<img src=x>\n[文件](file:///example)"
        source = self.store.import_text("示例原件", text)
        task = self.store.create_task(source["id"], "如何复核？", capability_category="R04")
        result = filled_result(task)
        first = result["capability_assets"][0]
        first["title"] = "候选一\n## 错误标题 [跳转](file:///example)"
        second = copy.deepcopy(first)
        second["title"] = "候选二"
        result["capability_assets"].append(second)
        self.store.submit_result(task["id"], result)
        self.store.review_task(task["id"], "approve", "仅测导出", expected_version=1)
        package = self.store.export_task(task["id"])
        markdown = (Path(package["path"]) / "capabilities.md").read_text()
        self.assertEqual(markdown.count("第一行原话"), 1)
        self.assertIn("    ## 来源标题\n    ```\n    <img src=x>", markdown)
        self.assertNotIn("\n## 错误标题", markdown)
        self.assertNotIn("[跳转](file:///example)", markdown)
        self.assertEqual(markdown.count("**出处**　证据 1"), 2)
        self.assertEqual(markdown.count("### 证据 1 · 示例原件"), 1)
