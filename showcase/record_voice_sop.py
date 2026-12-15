"""Capture the fictional voice-sop exercise in a fresh, loopback-only workspace."""
import json
from pathlib import Path
import re
import sys
import tempfile
from threading import Thread
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import Server

OUTPUT = ROOT / "dist/reel10/shots"


def record(browser, url, workspace):
    page = browser.new_page(viewport={"width": 1360, "height": 920}, device_scale_factor=2,
                            locale="zh-CN", reduced_motion="reduce")
    page.set_default_timeout(7000)
    errors, rects, regions = [], {}, {}
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(r.status) if r.status >= 400 else None)
    page.route("**/*", lambda req: req.continue_() if req.request.url.startswith(url) else req.abort())
    el = page.locator

    def shot(name, target, **areas):
        expect(target).to_be_visible()
        expect(el("#toast")).to_be_hidden(timeout=8500)
        page.mouse.move(1358, 918)
        if name not in ("search_blank", "search_one"):
            page.evaluate("document.activeElement?.blur()")
        page.evaluate("document.fonts.ready")
        visible = el("body").inner_text()
        assert not re.search(r"/Users/|/private/|/var/folders/|file://|https?://", visible)
        assert str(workspace) not in visible
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        rects[name] = target.bounding_box()
        regions[name] = {key: node.bounding_box() for key, node in areas.items()}
        if el("#modal").is_visible():
            regions[name]["dialog"] = el("#modal").bounding_box()
        page.screenshot(path=str(OUTPUT / (name + ".png")), animations="disabled", caret="hide")
        print(name, rects[name], flush=True)

    def center(element):
        element.evaluate("e => e.scrollIntoView({block:'center',behavior:'instant'})")

    page.goto(url)
    shot("home", el("#browse-examples"))
    el("#browse-examples").click()
    box = el("#kit-query")
    kit = el('[data-kit="voice-sop"]')
    expect(el(".kit-card:visible")).to_have_count(10)
    shot("gallery", box, template=kit)
    box.click()
    shot("search_blank", box)
    box.press_sequentially("录")
    shot("search_one", box)
    box.press_sequentially("音")
    expect(box).to_have_value("录音")
    shot("search", kit, query=box, title=kit.locator("strong"))
    kit.click()
    original = el(".kit-dialog summary").first
    shot("example", el("#kit-example"), original=original, template=el("#kit-text"),
         download=el("#kit-download"), apply=el("#kit-apply"))
    original.click()
    transcript = el(".kit-dialog pre")
    expect(transcript).to_contain_text("00:49")
    expect(transcript).to_contain_text("00:54")
    transcript.evaluate("e => e.scrollTop=e.scrollHeight")
    shot("original", transcript, example=el("#kit-example"), summary=original)
    original.click()
    el("#kit-example").click()
    expect(el("#review")).to_be_visible()
    expect(el("#export")).to_have_count(0)
    expect(el(".claim")).to_have_count(4)
    expect(el(".detail-meta")).to_contain_text("待人工审核")
    shot("task", el("#review"), title=el(".detail-title"), status=el(".detail-meta"),
         result=el(".section-title").first)
    card = el(".claim").filter(has_text="特批不能照搬")
    link = card.locator(".cite-link")
    center(card)
    shot("card", link, card=card, quote=card.locator("blockquote"))
    link.click()
    proof = el(".proof mark")
    expect(proof).to_contain_text("主管到场特批")
    assert proof.text_content() == link.get_attribute("data-quote")
    shot("proof", proof, excerpt=el(".proof-context"), close=el("#proof-close"))
    el("#proof-close").click()
    missing = el(".claim").filter(has_text="归还时留疑")
    center(missing)
    shot("missing", missing, tag=missing.locator(".tag"), limits=missing.locator("p").last)
    steps = el(".steps li")
    center(steps.first)
    shot("sop", steps.first, title=el(".section-title").filter(has_text="SOP"),
         second=steps.nth(1), third=steps.nth(2))
    center(el("#review"))
    el("#review").click()
    el("#review-note").fill("仅作带教演练。无吊牌交主管核查，污损处理人待补访。")
    el("#review-confirm").check()
    shot("review", el("#approve"), note=el("#review-note"), confirm=el("#review-confirm"))
    el("#approve").click()
    expect(el("#export")).to_be_visible()
    center(el("#export"))
    shot("approved", el("#export"), status=el(".detail-meta"), title=el(".detail-title"))
    el("#export").click()
    files = el(".file-links a")
    expect(files).to_have_count(5)
    sop = files.filter(has_text="SOP.md")
    exported = files.filter(has_text="SKILL.md")
    shot("export", sop, links=el(".file-links"), skill=exported)
    for node, fragment in [(sop, "样衣借出与归还核对"), (exported, "sample-loan-check")]:
        with page.expect_download() as saved:
            node.click()
        assert fragment in saved.value.path().read_text()
    el("#close-modal").click()
    el('[data-nav="community"]').click()
    kit.click()
    shot("apply", el("#kit-apply"), text=el("#kit-text"), example=el("#kit-example"))
    prompt = el("#kit-text").input_value()
    el("#kit-apply").click()
    mode = el('[data-studio-mode="sop"]')
    purpose = el("#studio-purpose")
    expect(mode).to_have_attribute("aria-pressed", "true")
    expect(purpose).to_have_value(prompt)
    expect(el("[data-studio-source]:checked")).to_have_count(0)
    center(purpose)
    shot("studio", purpose, mode=mode, modes=el(".studio-modes"))
    el('[data-nav="community"]').click()
    kit.click()
    shot("skill", el("#kit-download"), call=el("#kit-call"), copy=el("#kit-copy-call"),
         pane=el(".kit-reuse"))
    with page.expect_download() as saved:
        el("#kit-download").click()
    assert saved.value.suggested_filename == "distilldesk-voice-sop.zip"
    with ZipFile(saved.value.path()) as z:
        assert z.testzip() is None
        assert "distilldesk-voice-sop/SKILL.md" in z.namelist()
    assert not errors, errors
    page.close()
    for filename, data in [("rects", rects), ("regions", regions)]:
        (OUTPUT / f"{filename}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"PASS: {len(rects)} application states, exact quote, two exports and companion ZIP")


if __name__ == "__main__":
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
        with Server(("127.0.0.1", 0), Path(temp)) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                browser = pw.chromium.launch(channel="chrome")
                record(browser, f"http://127.0.0.1:{server.server_port}/", Path(temp))
                assert len(server.store.list_tasks()) == len(server.store.list_sources()) == 1
                assert server.store.get_task(1)["status"] == "EXPORTED"
                browser.close()
            finally:
                server.shutdown()
                thread.join()
