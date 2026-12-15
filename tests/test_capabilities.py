"""Enterprise task compatibility, evidence validation and HTTP export round trips."""
import copy
import hashlib
import json
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path

import test_http
from distill import Store
from test_core import valid_result


def evidence(segment):
    return {
        "source_id": segment["source_id"],
        "extraction_version_id": segment["extraction_version_id"],
        "segment_id": segment["id"],
        "quote": segment["text"],
    }


def judgment_result(task):
    result = valid_result(task["segments"][0])
    refs = [evidence(segment) for segment in task["segments"]]
    result.update(
        schema_version="enterprise.v1",
        capability_category="R04",
        capability_assets=[{
            "title": "售后升级判断",
            "limitations": "只有客服转接场景有依据。",
            "evidence": copy.deepcopy(refs),
            "payload": {
                "WHEN": "接到售后投诉时",
                "INPUT": ["用户诉求", "处理记录"],
                "IF": "同一问题已交接仍未处理",
                "THEN": "转交主管复核",
                "BECAUSE": "工单记录反映处理链路中断",
                "EXCEPT": ["仅查询既有处理进度"],
                "EVIDENCE": refs,
                "CONFIDENCE": "候选规则，需留出工单试用",
                "ESCALATE": "原始工单缺失时提交主管人工确认",
            },
        }],
    )
    return result


class EnterpriseHTTPTests(unittest.TestCase):
    setUp = test_http.HTTPTests.setUp
    tearDown = test_http.HTTPTests.tearDown
    request = test_http.HTTPTests.request

    def json_request(self, route, payload=None):
        status, raw, _ = self.request(route, payload)
        self.assertEqual(status, 200, raw)
        return json.loads(raw)

    def group_request(self):
        a = self.server.store.import_text("客服记录", "同一问题已交接仍未处理")
        b = self.server.store.import_text("处理规范", "缺少原始工单时交主管确认")
        return {"source_ids": [a["id"], b["id"], b["id"]], "title": "客服资料夹",
                "purpose": "识别转接情境", "creation_key": "support-folder", "capability_category": "R04"}

    def test_catalog_and_group_create_retry(self):
        catalog = self.json_request("/api/capabilities")["categories"]
        self.assertEqual({row["id"] for row in catalog}, {"R%02d" % i for i in range(1, 14)})
        self.assertEqual(len(catalog), 13)
        self.assertEqual(len({row["level"] for row in catalog}), 4)
        self.assertEqual(len({row["method"] for row in catalog}), 8)
        data = self.group_request()
        self.assertEqual(self.request("/api/tasks", dict(data, capability_category="R14"))[0], 400)
        task = self.json_request("/api/tasks", data)
        self.assertEqual(task["capability_category"], "R04")
        self.assertEqual(len(task["source_ids"]), 2)
        self.assertEqual(self.json_request("/api/tasks", data)["id"], task["id"])
        self.assertEqual(self.request("/api/tasks", dict(data, capability_category="R01"))[0], 400)
        self.assertEqual(len(self.json_request("/api/tasks")), 1)
        for category in catalog:
            with self.subTest(category=category["id"]):
                task = self.json_request("/api/tasks", {"source_id": data["source_ids"][0],
                    "purpose": category["name"], "capability_category": category["id"]})
                status, packet, _ = self.request("/api/tasks/%d/packet" % task["id"])
                self.assertEqual(status, 200)
                packet_text = packet.decode()
                for marker in [category["id"], "enterprise.v1", "capability_assets"]:
                    self.assertIn(marker, packet_text)
                schema_section = packet_text.split("## Required Result JSON Schema", 1)[1]
                template = schema_section.split("```json\n", 1)[1].split("\n```", 1)[0]
                ref = evidence(task["segments"][0])
                filled = json.loads(template, object_hook=lambda obj: ref if set(obj) == set(ref) else obj)
                filled.update(valid_result(task["segments"][0]))
                accepted = self.json_request("/api/tasks/%d/result" % task["id"], {"result": filled})
                self.assertEqual(accepted["result"]["result"], filled)

    def test_review_exports_all_typed_fields_against_both_frozen_sources(self):
        task = self.json_request("/api/tasks", self.group_request())
        base = "/api/tasks/%d" % task["id"]
        self.server.store.add_transcript(task["source_ids"][1], "新版本证据", "manual_transcript")
        result = judgment_result(task)
        second = copy.deepcopy(result["capability_assets"][0])
        second["title"] = "资料缺失的处理"
        result["capability_assets"].append(second)
        self.json_request(base + "/result", {"result": result})
        stored = Store(self.tmp.name).get_task(task["id"])["result"]["result"]
        self.assertEqual(stored, result)
        self.assertEqual(self.request(base + "/export", {})[0], 400)
        self.assertEqual(self.request(base + "/download?file=capabilities.json")[0], 400)
        self.assertEqual(self.request(base + "/review",
            {"decision": "approve", "note": "复核", "expected_version": 2})[0], 400)
        self.json_request(base + "/review", {"decision": "approve", "note": "复核", "expected_version": 1})
        manifest = self.json_request(base + "/export", {})
        for name in ("capabilities.json", "capabilities.md"):
            status, raw, _ = self.request(base + "/download?file=" + name)
            self.assertEqual(status, 200)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), manifest["file_hashes"][name])
            if name.endswith(".json"):
                package = json.loads(raw)
                self.assertEqual(package["capability_assets"], result["capability_assets"])
                self.assertEqual(package["maturity"], "M2")
                self.assertEqual(package["validation_status"], "candidate_untested")
            else:
                for phrase in [second["title"], second["payload"]["EXCEPT"][0], second["payload"]["BECAUSE"],
                               second["payload"]["ESCALATE"], "缺少原始工单时交主管确认"]:
                    self.assertIn(phrase, raw.decode())
        path = Path(manifest["path"]) / "capabilities.json"
        path.write_text("damaged")
        repaired = self.json_request(base + "/export", {})
        self.assertEqual(repaired["file_hashes"], manifest["file_hashes"])
        self.assertEqual(json.loads(path.read_bytes()), package)

    def test_unsupported_or_unpinned_payloads_leave_prior_revision_intact(self):
        task = self.json_request("/api/tasks", self.group_request())
        endpoint = "/api/tasks/%d/result" % task["id"]
        good = judgment_result(task)
        self.json_request(endpoint, {"result": good})
        asset = good["capability_assets"][0]
        foreign = self.server.store.import_text("无关", "未收录的证据")
        ref = asset["evidence"][0]
        tests = {
            "missing enterprise fields": valid_result(task["segments"][0]),
            "unsupported version": dict(good, schema_version="enterprise.future"),
            "wrong category": dict(good, capability_category="R03"),
            "unknown top level key": dict(good, decision_memo="会被丢失"),
            "unknown standard field": dict(good, skill=dict(good["skill"], extra_instruction="不得静默丢失")),
            "missing asset": dict(good, capability_assets=[]),
        }
        patches = {
            "unknown asset field": {"maturity": "M5"},
            "unknown typed field": {"payload": dict(asset["payload"], M3=True)},
            "missing exception": {"payload": {k: v for k, v in asset["payload"].items() if k != "EXCEPT"}},
            "quote absent": {"evidence": [dict(ref, quote="此文不存在")]},
            "foreign source": {"evidence": [dict(ref, source_id=foreign["id"])]},
            "boolean segment ID": {"evidence": [dict(ref, segment_id=True)]},
            "later extraction": {"evidence": [dict(ref, extraction_version_id=ref["extraction_version_id"] + 100)]},
            "unbound decision evidence": {"payload": dict(asset["payload"], EVIDENCE=[evidence(foreign["segments"][0])])},
        }
        for name, patch in patches.items():
            tests[name] = dict(good, capability_assets=[dict(asset, **patch)])
        for name, invalid in tests.items():
            with self.subTest(name=name):
                self.assertEqual(self.request(endpoint, {"result": invalid})[0], 400)
        reloaded = self.server.store.get_task(task["id"])["result"]
        self.assertEqual(reloaded["version"], 1)
        self.assertEqual(reloaded["result"], good)


class LegacyMigrationTests(unittest.TestCase):
    def test_old_task_with_result_retains_evidence_version_and_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(tmp)
            source = store.import_text("旧资料", "旧版本证据")
            task = store.create_task(source["id"], "复核旧资料")
            result = valid_result(task["segments"][0])
            store.submit_result(task["id"], result)
            store.review_task(task["id"], "approve", "人工核对")
            manifest = store.export_task(task["id"])
            with closing(sqlite3.connect(store.db_path)) as conn, conn:
                conn.execute("ALTER TABLE tasks DROP COLUMN capability_category")
            reopened = Store(tmp)
            old = reopened.get_task(task["id"])
            self.assertIsNone(old["capability_category"])
            self.assertEqual(old["result"]["result"], result)
            self.assertEqual(old["source_version_id"], task["source_version_id"])
            self.assertEqual(reopened.export_task(old["id"])["file_hashes"], manifest["file_hashes"])
            ordinary = reopened.create_task(source["id"], "普通蒸馏")
            with self.assertRaises(ValueError):
                reopened.submit_result(ordinary["id"], judgment_result(ordinary))
            self.assertIsNone(reopened.get_task(ordinary["id"])["result"])
            enterprise = reopened.create_task(source["id"], "情境判断", capability_category="R04")
            self.assertEqual(reopened.submit_result(enterprise["id"], judgment_result(enterprise))["status"],
                             "WAITING_REVIEW")
