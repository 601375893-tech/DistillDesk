"""Exercise the complete local case workflow and save only its public UI states."""
import json
import tempfile
import sys
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import Server

OUTPUT = ROOT / "dist/showcase/shots"


def check(browser, url, width, height, data):
    large = width == 1360
    page = browser.new_page(viewport={"width":width, "height":height},
                            device_scale_factor=2 if large else 1, locale="zh-CN")
    page.set_default_timeout(5000)
    errors, rects = [], {}
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("response", lambda r: errors.append(str(r.status)) if r.status >= 400 else None)
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
    el = page.locator

    def shot(name, target):
        expect(target).to_be_visible()
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (width, name)
        assert page.evaluate("Array.from(document.querySelectorAll('dialog[open]')).every(d=>d.scrollWidth<=d.clientWidth+2)"), name
        if large:
            matches = page.evaluate("""path=>Array.from(document.querySelectorAll("body *")).filter(
                e=>e.getClientRects().length && Array.from(e.childNodes).some(
                  n=>n.nodeType===3 && n.textContent.includes(path))).map(e=>[e.tagName,e.className,e.parentElement.id])""", str(data))
            assert not matches, matches
            rects[name] = target.bounding_box()
            page.screenshot(path=str(OUTPUT / (name+".png")), animations="disabled")
        if width == 390 and name in ("gallery", "example"):
            page.screenshot(path=str(OUTPUT / (name+"-mobile.png")), animations="disabled")

    def center(t):
        t.evaluate("e=>e.scrollIntoView({block:'center'})")

    page.goto(url)
    shot("home", el("#browse-examples"))
    el("#browse-examples").click()
    center(el("#field-case"))
    shot("gallery", el("#field-case"))
    expect(el(".kit-card")).to_have_count(10)
    for kind in ("knowledge", "enterprise", "project"):
        el(f'[data-kind="{kind}"]').click()
        expect(el(".kit-card:visible").first).to_have_attribute("data-family", kind)
    el('[data-kind="all"]').click()
    el("#field-case").click()
    shot("example", el("#kit-example"))
    el(".kit-dialog summary").first.click()
    expect(el(".kit-dialog pre")).to_contain_text("889379")
    shot("originals", el(".kit-dialog pre"))
    el(".kit-dialog summary").first.click()
    el("#kit-example").click()
    expect(el("#review")).to_be_visible()
    expect(el("#export")).to_have_count(0)
    expect(el(".claim")).to_have_count(4)
    shot("task", el("#review"))
    card = el(".claim").nth(2)
    link = card.locator(".cite-link")
    center(card)
    shot("card", link)
    link.click()
    proof = el(".proof mark")
    expect(proof).to_contain_text("108 个文件")
    assert proof.text_content() == link.get_attribute("data-quote")
    shot("proof", proof)
    el("#proof-close").click()
    center(el(".steps li").nth(1))
    shot("sop", el(".steps li").nth(1))
    center(el("#review"))
    el("#review").click()
    el("#review-note").fill("演示审核，仅核对发布包和源码。测试结果另查运行记录。")
    el("#review-confirm").check()
    shot("review", el("#approve"))
    el("#approve").click()
    shot("approved", el("#export"))
    if large:
        expect(el("#toast")).to_be_hidden(timeout=8000)
    el("#export").click()
    expect(el(".file-links a")).to_have_count(5)
    sop = el('.file-links a').filter(has_text="SOP.md")
    shot("export", sop)
    with page.expect_download() as saved:
        sop.click()
    assert "复核清单" in saved.value.path().read_text()
    el("#close-modal").click()
    el('[data-nav="community"]').click()
    center(el('[data-kit="voice-sop"]'))
    shot("kits", el('[data-kit="voice-sop"]'))
    el('[data-kit="voice-sop"]').click()
    shot("apply", el("#kit-apply"))
    expected = el("#kit-text").input_value()
    el("#kit-apply").click()
    expect(el("#studio-purpose")).to_have_value(expected)
    expect(el("[data-studio-source]:checked")).to_have_count(0)
    center(el("#studio-purpose"))
    shot("studio", el("#studio-purpose"))
    for kind in ("enterprise", "project"):
        el('[data-nav="community"]').click()
        el(f'[data-family="{kind}"]').first.click()
        expected = el("#kit-text").input_value()
        el("#kit-apply").click()
        expect(el("#enterprise-purpose" if kind=="enterprise" else "#studio-purpose")).to_have_value(expected)
    # A new template must not silently inherit a different project's references.
    el("#studio-title").fill("Draft retained")
    el("[data-studio-source]").first.check()
    previous = el("#studio-purpose").input_value()
    assert page.evaluate("Boolean(desktopExitReason())")
    el('[data-nav="community"]').click()
    el('[data-family="project"]:visible').last.click()
    prompted = []
    def decline(dialog):
        prompted.append(dialog.message)
        dialog.dismiss()
    page.once("dialog", decline)
    el("#kit-apply").click()
    assert prompted and "已选 1 份" in prompted[0]
    el("#close-modal").click()
    el('[data-nav="project"]').click()
    expect(el("#studio-title")).to_have_value("Draft retained")
    expect(el("#studio-purpose")).to_have_value(previous)
    expect(el("[data-studio-source]:checked")).to_have_count(1)
    el('[data-nav="community"]').click()
    skills=el('.kit-tools .button-link')
    center(skills)
    shot("skills", skills)
    with page.expect_download() as saved:
        skills.click()
    assert saved.value.suggested_filename == "DistillDesk-Skills.zip"
    assert not errors, errors
    if large:
        (OUTPUT / "rects.json").write_text(json.dumps(rects, indent=2))
    page.close()
    print(width, "OK, task + evidence + simulated review + SOP + templates + Skill ZIP")


if __name__ == "__main__":
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as base, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        try:
            for w, h in ((1360, 920), (390, 844), (320, 740)):
                d = Path(base) / str(w)
                with Server(("127.0.0.1", 0), d) as server:
                    thread = Thread(target=server.serve_forever, daemon=True)
                    thread.start()
                    try:
                        check(browser, f"http://127.0.0.1:{server.server_port}/", w, h, d)
                        assert len(server.store.list_sources()) == 4
                        assert len(server.store.list_tasks()) == 1
                    finally:
                        server.shutdown()
                        thread.join()
        finally:
            browser.close()
