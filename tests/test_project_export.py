"""Verify self-contained project deliverables using synthetic evidence only."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from distill import project_export, projects
from test_projects import fixture, sample_result


def reviewed(mode):
    task = fixture(mode)
    task["project"]["references"] = [{"source_id": 1, "use": "核对受理流程"}]
    for source, segment in zip(task["sources"], task["segments"]):
        source.update(source_version_id=segment["extraction_version_id"], sha256="1"*64,
                      source_version={"version": 1, "method": "import_text"},
                      path="/local-only/private", links=[{"url": "https://example.org/private-link"}])
    result = projects.validate_result(task, sample_result(task))
    task.update(status="APPROVED", result={"version": 3, "status": "APPROVED", "result": result})
    return task


class ProjectExportTests(unittest.TestCase):
    def collect(self, task):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            project_export.write(dest, task)
            output = {file.name: file.read_text(encoding="utf-8") for file in dest.iterdir()}
        self.assertCountEqual(project_export.files(task), output)
        return output

    def test_mode_specific_reports_include_versioned_evidence_and_no_internal_paths(self):
        for mode in projects.MODE_LABELS:
            with self.subTest(mode=mode):
                task = reviewed(mode)
                result = task["result"]["result"]
                files = self.collect(task)
                expected = {"project.md", "project.json", "evidence.md"}
                if mode in ("A", "C"):
                    expected.add("call-chain.md")
                    for field in ("business_flow", "call_graph"):
                        for line in result[field].splitlines():
                            self.assertIn("    " + line, files["call-chain.md"])
                    self.assertIn("调用节点", files["call-chain.md"])
                if mode != "A":
                    expected.add("acceptance.md")
                    for v in ("R01", "T01", "未执行", "E01"):
                        self.assertIn(v, files["acceptance.md"])
                if mode in ("B", "C"):
                    expected.add("task-spec.md")
                    for v in (task["purpose"], result["task_spec"], "T01", "E02", "另行授权"):
                        self.assertIn(v, files["task-spec.md"])
                if mode == "C":
                    self.assertIn(result["rollback"], files["task-spec.md"])
                self.assertSetEqual(set(files), expected)
                doc = json.loads(files["project.json"])
                self.assertEqual(doc["result"], result)
                self.assertEqual(doc["task_version"], 3)
                self.assertEqual(doc["sources"][0]["source_version_id"], 24)
                self.assertNotIn("private", "".join(files.values()))
                for name in ("project.md", "evidence.md"):
                    for item in ("E01", "E02", "核对受理流程", "V3", "先提交工单", "核实重复受理"):
                        self.assertIn(item, files[name])
                if mode == "A":
                    self.assertNotIn("任务书", files["project.md"])
                    self.assertNotIn("验收设计", files["project.md"])

    def test_brief_only_scope_and_literal_quotes(self):
        task = reviewed("plan")
        task["brief_only"] = True
        task["title"] = '方案\\测试\n# 第二标题 <img src=x>'
        task["result"]["result"]["evidence"][0]["quote"] = "原文\n```\n# 仅资料"
        output = self.collect(task)
        self.assertTrue(json.loads(output["project.json"])["brief_only"])
        self.assertIn("仅依据项目简报", output["project.md"])
        self.assertNotIn("<img", output["project.md"])
        self.assertNotIn("\n# 第二标题", output["project.md"])
        self.assertIn("    原文\n    ```\n    # 仅资料", output["evidence.md"])

    @unittest.skipUnless(shutil.which("node"), "Node required for browser renderer")
    def test_browser_renders_each_mode_as_text(self):
        results = [reviewed(m)["result"]["result"] for m in projects.MODE_LABELS]
        for result in results:
            result["summary"] = "<script>x</script>"
            result["evidence"][0]["quote"] = "</blockquote><iframe>"
            if "call_graph" in result:
                result["call_graph"] += "\n</code><img src=x>"
        script = Path(__file__).resolve().parents[1] / "web" / "project-result.js"
        program = r"""
        const fs=require('fs'), vm=require('vm');
        const ctx=vm.createContext({esc:v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')});
        vm.runInContext(fs.readFileSync(process.argv[1],"utf8"),ctx);
        process.stdout.write(JSON.stringify(JSON.parse(fs.readFileSync(0,"utf8")).map(ctx.projectResultHtml)));
        """
        response = subprocess.run(["node", "-e", program, str(script)], check=True, text=True,
                                  input=json.dumps(results), capture_output=True, timeout=10)
        for result, markup in zip(results, json.loads(response.stdout)):
            self.assertNotRegex(markup, r"<(script|img|iframe)")
            self.assertIn("&lt;script&gt;", markup)
            self.assertIn('data-evidence="11"', markup)
            self.assertEqual("Mermaid 源码" in markup, result["mode"] in ("A", "C"))
            self.assertEqual("独立任务书" in markup, result["mode"] in ("B", "C"))
            self.assertEqual("T01" in markup, result["mode"] != "A")
            self.assertEqual("回退步骤" in markup, result["mode"] == "C")
