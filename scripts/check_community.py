"""Local browser checks for task-to-template routing. Use Playwright with Chrome."""
from pathlib import Path
import sys
import tempfile
from threading import Thread
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from community.kits import catalog
from server import Server


def check(browser, url, width, output):
    page = browser.new_page(viewport={"width": width, "height": 900}, locale="zh-CN")
    page.set_default_timeout(4500)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda r: errors.append(str(r.status)) if r.status >= 400 else None)
    page.on("dialog", lambda d: d.accept())
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
    # Do not touch the user's clipboard.
    page.add_init_script("""Object.defineProperty(navigator,'clipboard',{
        value:{writeText: async text => window.lastCopy=text}})""")
    el = page.locator
    page.goto(url + "#community")
    expect(el(".kit-card:visible")).to_have_count(10)
    expect(el("#kit-count")).to_have_text("10 个模板")
    expect(el(".kit-tools h2")).to_have_text("Skill 资源包 · 13 套")
    expect(el(".kit-tabs button")).to_have_text(["全部", "知识蒸馏", "项目蒸馏", "企业能力蒸馏"])
    expect(el(".kit-group")).to_have_count(1)
    expect(el(".kit-group h2")).to_have_text("通用任务")
    expect(el(".kits")).not_to_contain_text("经营实战")
    expect(el(".kits")).not_to_contain_text("更多练习")
    page.screenshot(path=str(output / f"start-{width}.png"), full_page=True)
    for term, target in {"读书": "book-action", "竞品": "reference-prd", "成片": "video-structure"}.items():
        el("#kit-query").fill(term)
        expect(el(f'[data-kit="{target}"]')).to_be_visible()
    el("#kit-query").fill("")
    el("#kit-material").select_option(label="录音访谈")
    expect(el('[data-kit="voice-sop"]')).to_be_visible()
    el("#kit-query").fill("SOP")
    expect(el('[data-kit="voice-sop"]')).to_be_visible()
    el("#kit-query").fill("not-a-real-template")
    expect(el("#kit-empty")).to_be_visible()
    el("#kit-reset").click()
    for kind, count in [("knowledge", 5), ("project", 4), ("enterprise", 1)]:
        el(f'[data-kind="{kind}"]').click()
        expect(el(".kit-card:visible")).to_have_count(count)
        expect(el("#kit-count")).to_have_text(f"{count} 个模板")
    el("#kit-reset").click()
    for term in ("瑜伽", "还要再打一次样", "顾客说“太紧”", "直播花不动", "运动服饰卖点逐句审稿"):
        el("#kit-query").fill(term)
        expect(el(".kit-card:visible")).to_have_count(0)
        expect(el("#kit-empty")).to_be_visible()
    el("#kit-reset").click()
    expect(el(".kit-card:visible")).to_have_count(10)
    for item in catalog():
        if width != 1360 and item["id"] not in ("voice-sop", "reference-prd", "decision-log"):
            continue
        el('[data-kit="' + item["id"] + '"]').click()
        if item["id"] == "voice-sop":
            page.screenshot(path=str(output / f"detail-{width}.png"))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert page.evaluate("document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth+2")
        expect(el("#kit-call")).to_have_value(item["try_prompt"])
        el("#kit-copy-call").click()
        assert page.evaluate("window.lastCopy") == item["try_prompt"]
        prompt = item["template"] + " 仅用于隔离验证"
        el("#kit-text").fill(prompt)
        el("#kit-copy").click()
        assert page.evaluate("window.lastCopy") == prompt
        with page.expect_download() as event:
            el("#kit-download").click()
        assert event.value.suggested_filename == item["skill"] + ".zip"
        with ZipFile(event.value.path()) as f:
            assert item["skill"] + "/SKILL.md" in f.namelist()
        el("#kit-apply").click()
        if item["kind"] == "enterprise":
            expect(el("#enterprise-category")).to_have_value(item["category"])
            expect(el("#enterprise-purpose")).to_have_value(prompt)
        else:
            expect(el('[data-studio-mode][aria-pressed="true"]')).to_have_attribute(
                "data-studio-mode", item["direction"] or item["mode"])
            expect(el("#studio-purpose")).to_have_value(prompt)
        el('[data-nav="community"]').click()
    assert not errors, errors
    page.close()
    print(width, "OK: search, copy handlers, downloads, template mapping")


if __name__ == "__main__":
    dest = ROOT / "dist/community-qa"
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
        with Server(("127.0.0.1", 0), Path(d)) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                browser = pw.chromium.launch(channel="chrome")
                for width in (1360, 390, 320):
                    check(browser, f"http://127.0.0.1:{server.server_port}/", width, dest)
                assert not server.store.list_sources() and not server.store.list_tasks()
                browser.close()
            finally:
                server.shutdown()
                thread.join()
