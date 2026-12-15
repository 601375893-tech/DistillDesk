"""Check the assembled, offline learning folder with Playwright and local Chrome."""
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote
from zipfile import ZipFile

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from community.kits import catalog
from community.resources import NAMES


def check(folder):
    guide = folder / "00-使用指南.html"
    library = folder / "01-案例与模板"
    examples = catalog()
    for file in [guide, *library.glob("*.html")]:
        for link in re.findall(r'(?:href|src|poster)="([^"]+)"', file.read_text()):
            assert link.startswith("#") or (file.parent / unquote(link)).is_file(), (file, link)
    packets = list(library.glob("*/任务包.md"))
    assert len(packets) == len(examples) + 1
    for packet in packets:
        subprocess.run([sys.executable, "-B", "-S", ROOT / "skills/check_result.py", packet,
                        packet.with_name("本例回填.json")], check=True, stdout=subprocess.DEVNULL)
        assert "$distilldesk-" in packet.with_name("Skill调用语.txt").read_text()
    for name in NAMES:
        with ZipFile(folder / "02-Skills/单独取用" / (name + ".zip")) as archive:
            assert archive.testzip() is None
            assert [p for p in archive.namelist() if p.endswith("/SKILL.md")] == [name + "/SKILL.md"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1360, "height": 900})
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.set_default_timeout(5000)
        # Exercise the copy action without overwriting the user's clipboard.
        page.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
            value: {writeText: async value => window.copied = value}})""")
        page.goto(guide.as_uri())
        el = page.locator
        page.wait_for_function("document.querySelector('video').duration === 60")
        expect(el(".kit:visible")).to_have_count(len(examples))
        for item in examples:
            card = el(".kit").filter(has=page.get_by_role("heading", name=item["title"], exact=True))
            expect(card).to_have_count(1)
            assert card.locator("textarea").all_text_contents() == [item["template"], item["try_prompt"]]
            assert card.locator("a[download]").get_attribute("href").endswith("/" + item["skill"] + ".zip")
        expect(el("#track")).to_have_count(0)
        expect(el(".track")).to_have_count(1)
        expect(el("body")).not_to_contain_text("经营实战")
        expect(el("body")).not_to_contain_text("更多练习")
        for selector, field in [("#family", "kind"), ("#material", "materials")]:
            for value in el(selector + " option").evaluate_all("opts => opts.map(x=>x.value).filter(Boolean)"):
                el(selector).select_option(value)
                expect(el(".kit:visible")).to_have_count(sum(value in x[field].split("、") for x in examples))
            el("#reset").click()
        el("#search").fill("missing-template-9999")
        expect(el(".kit:visible")).to_have_count(0)
        el("#reset").click()
        el("#search").fill("distilldesk-book-action")
        expect(el(".kit:visible")).to_have_count(1)
        el(".kit:visible summary").click()
        for index, box in enumerate(el(".kit:visible textarea").all()):
            box.fill(f"copy {index}")
            el(".kit:visible button").nth(index).click()
            assert page.evaluate("window.copied") == box.input_value()
        for width in (320, 390, 1360):
            page.set_viewport_size({"width": width, "height": 850})
            for file in [guide, *library.glob("*.html")]:
                page.goto(file.as_uri())
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (file, width)
        assert not errors, errors
        browser.close()
    print(f"PASS: {len(examples)} templates, {len(packets)} packets, {len(NAMES)} skills, links, "
          "filters, copy handler, video metadata and 320/390/1360 px")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
