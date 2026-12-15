"""Replay a folder import in a new, temporary store. No network or model required."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from threading import Thread

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from distill import Store, __version__
from community.kits import bind_evidence

NOTES = HERE / "运动服饰上新演练"
PURPOSE = "给新同事一份上新预览检查单，逐项注明卖点、库存和审核要求的出处，写清遇到异常怎么办。"
NOTE = "虚构演练，模拟审核，仅用于复验导出。"


def checks(store):
    task, = store.list_tasks()
    if task["title"] != NOTES.name or len(task["source_ids"]) != 3:
        raise ValueError("文件夹未形成一项含三份资料的任务")
    result = bind_evidence(task, json.loads((HERE / "result.json").read_text(encoding="utf-8")))
    pinned = {s["id"]: s["source_title"] for s in task["segments"]}
    if [pinned[c["segment_id"]] for c in result["cards"]] != result["sop"]["inputs"]:
        raise ValueError("引文来源与对应原件不符")
    swapped = deepcopy(result)
    swapped["cards"][0]["segment_id"] = swapped["cards"][1]["segment_id"]
    try:
        store.preview_result(task["id"], swapped)
    except ValueError as exc:
        if "not an exact segment substring" not in str(exc):
            raise
    else:
        raise ValueError("错配引用未被拦截")
    return task["id"], result


def browser_check(data, folder, channel):
    from playwright.sync_api import expect, sync_playwright
    from server import Server

    with Server(("127.0.0.1", 0), data) as server, sync_playwright() as pw:
        url = f"http://127.0.0.1:{server.server_port}/"
        browser = pw.chromium.launch(channel=channel)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            page = browser.new_page(locale="zh-CN")
            page.set_default_timeout(8000)
            page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
            page.goto(url)
            el = page.locator
            el("#import-button").click()
            el("#folder-tab").click()
            el("#folder").set_input_files(folder)
            el("#folder-purpose").fill(PURPOSE)
            expect(el("#folder-summary")).to_contain_text("可导入 3 个")
            el("#submit-import").click()
            expect(el("#folder-task")).to_be_visible()
            print(el("#folder-summary").inner_text())
            el("#folder-task").click()
            expect(el("[data-task-source]")).to_have_count(3)
            tid, result = checks(server.store)
            el("#submit-result").click()
            el("#result-json").fill(json.dumps(result, ensure_ascii=False))
            el("#check-result").click()
            expect(el("#result-check")).to_contain_text("3 张知识卡")
            el("#save-result").click()
            expect(el("#review")).to_be_visible()
            expect(el("#export")).to_have_count(0)
            for i, card in enumerate(result["cards"]):
                el(".claim .cite-link").nth(i).click()
                expect(el(".proof mark")).to_have_text(card["quote"])
                expect(el(".proof")).to_contain_text(result["sop"]["inputs"][i])
                el("#proof-close").click()
            el("#review").click()
            el("#review-note").fill(NOTE)
            el("#review-confirm").check()
            el("#approve").click()
            el("#export").click()
            expect(el(".file-links")).to_contain_text("SOP.md")
            print(f"Chromium {browser.version} · 三处高亮引文与来源逐一匹配")
            return server.store, tid, result
        finally:
            browser.close()
            server.shutdown()
            thread.join()


def replay(ui=False, channel=None):
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "workspace"
        folder = Path(tmp) / NOTES.name
        folder.mkdir()
        names = json.loads((HERE / "result.json").read_text(encoding="utf-8"))["sop"]["inputs"]
        for name in names:
            if Path(name).name != name or (NOTES / name).is_symlink():
                raise ValueError("演练只读取指定的本地样本")
            (folder / name).write_bytes((NOTES / name).read_bytes())
        if ui:
            store, tid, result = browser_check(data, folder, channel)
        else:
            store = Store(data)
            ids = [store.import_file(folder / name)["id"] for name in names]
            store.create_task(source_ids=ids, title=folder.name, purpose=PURPOSE)
            tid, result = checks(store)
            store.submit_result(tid, result, expected_version=0, expected_status="WAITING_RESULT")
            store.review_task(tid, "approve", NOTE, expected_version=1)
            store.export_task(tid)
        if store.get_task(tid)["status"] != "EXPORTED":
            raise ValueError("没有导出")
        export, = store.exports_dir.glob("task-*")
        knowledge = (export / "knowledge.md").read_text(encoding="utf-8")
        sop = (export / "SOP.md").read_text(encoding="utf-8")
        for card, name in zip(result["cards"], names, strict=True):
            if card["quote"] not in knowledge or name not in knowledge:
                raise ValueError("导出缺少原文或出处")
        if any(step["action"] not in sop for step in result["sop"]["steps"]):
            raise ValueError("SOP 缺少执行步骤")
        print(f"DistillDesk {__version__} · 3 份原件 → 1 项任务 → 3 条独立引用，拦截 1 次错配，模拟审核后导出成功。")
        return sop


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ui", action="store_true", help="使用已安装的 Playwright 和 Chromium 走浏览器流程")
    parser.add_argument("--channel", help="指定浏览器通道，例如 chrome")
    parser.add_argument("--output", type=Path, help="保留工作台导出的 SOP，需指定一个新文件")
    args = parser.parse_args()
    output = replay(args.ui, args.channel)
    if args.output:
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(output)
