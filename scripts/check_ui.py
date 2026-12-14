"""Optional browser smoke test. Only the built-in fictional workspace is served."""
import argparse
import sys
import tempfile
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.demo import build
from server import Server


def check(browser, url, width, height, images):
    page = browser.new_page(viewport={"width": width, "height": height}, locale="zh-CN")
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("response", lambda r: errors.append(r.status) if r.status >= 400 else None)
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
    el = page.locator

    def capture(name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
        assert not errors, errors
        if images and width == 1360:
            images.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=str(images / (name + ".png")), animations="disabled")

    try:
        page.goto(url)
        expect(el("#demo-strip")).to_be_visible()
        expect(el("[data-task]")).to_have_count(2)
        el("#demo-help").click()
        expect(el("#modal")).to_contain_text("示例")
        el("#close-modal").click()
        el('[data-task="1"]').click()
        link = el(".claim .cite-link").first
        expect(link).to_be_visible()
        el(".claim").first.evaluate("e => e.scrollIntoView({block:'center'})")
        capture("cards")
        link.click()
        expect(el(".proof mark")).to_be_visible()
        assert el(".proof mark").text_content() == link.get_attribute("data-quote")
        expect(el(".proof")).to_contain_text("文字版本")
        capture("evidence")
        el("#proof-close").click()
        el('[data-nav="tasks"]').click()
        el('[data-task="2"]').click()
        expect(el("#review")).to_be_visible()
        expect(el("#export")).to_have_count(0)
        expect(el(".pr-intro")).to_be_visible()
        for mode in ("knowledge", "project"):
            el(f'[data-nav="{mode}"]').click()
            expect(el("[data-studio-source]")).to_have_count(4)
            if mode == "project":
                el('[data-studio-mode="C"]').click()
                el("#studio-title").fill("折页笔记 · 导出前的范围确认")
                el("#studio-purpose").fill("导出前显示当前筛选条件和篇数，保留原有导出流程。")
                el("#studio-acceptance").fill("筛选后剩一篇时，明确提示只导出这一篇。")
                el('[data-studio-source="4"]').check()
                el('[data-studio-source="3"]').check()
                el('[data-studio-use="4"]').fill("核对产品设计边界")
                el('[data-studio-use="3"]').fill("对照复现记录")
                el("#studio-title").evaluate("e=>e.blur()")
                page.evaluate("window.scrollTo(0,0)")
                capture("project")
        el('[data-nav="enterprise"]').click()
        expect(el("#enterprise-category option")).to_have_count(13)
        assert not errors, errors
        print(f"{width} x {height} OK")
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", type=Path, help="write sample screenshots to this directory")
    parser.add_argument("--channel", help="use an installed Chromium channel, e.g. chrome")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as d:
        data = Path(d) / "sample"
        build(data)
        with Server(("127.0.0.1", 0), data) as server, sync_playwright() as pw:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                browser = pw.chromium.launch(channel=args.channel)
                for width, height in [(1360, 920), (390, 844), (320, 740)]:
                    check(browser, f"http://127.0.0.1:{server.server_port}/", width, height, args.images)
                browser.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
