"""Capture the three distillation views in a temporary offline meeting workspace."""
import json
from pathlib import Path
import re
import sys
import tempfile
from threading import Thread

from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import Server
from showcase.meeting_demo import build

OUT = ROOT / "dist/meeting/shots"
QUOTE = "散会前，每件事都要说清谁负责、什么时候交、交付什么。"


def sheet(rects):
    board = Image.new("RGB", (3*500, ((len(rects)+2)//3)*366), "#103936")
    for i, key in enumerate(rects):
        x, y = i%3*500, i//3*366
        with Image.open(OUT/(key+".png")) as im:
            assert im.size == (2720, 1840)
            im.thumbnail((495, 335), Image.Resampling.LANCZOS)
            board.paste(im,(x,y))
        ImageDraw.Draw(board).text((x+5,y+338),key,fill="white",font_size=18)
    board.save(OUT/"contact.jpg",quality=92)


def record(browser, server, ids):
    url = f"http://127.0.0.1:{server.server_port}/"
    tasks = {name: server.store.get_task(tid) for name, tid in ids.items()}
    page = browser.new_page(viewport={"width":1360,"height":920},device_scale_factor=2,
                            locale="zh-CN",reduced_motion="reduce")
    page.set_default_timeout(6500)
    errors, rects, regions = [], {}, {}
    page.on("pageerror",lambda exc:errors.append(str(exc)))
    page.on("response",lambda r:errors.append(r.status) if r.status>=400 else None)
    page.route("**/*",lambda req:req.continue_() if req.request.url.startswith(url) else req.abort())
    el = page.locator

    def center(locator):
        locator.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")

    def shot(key, target, **areas):
        expect(target).to_be_visible()
        expect(el("#toast")).to_be_hidden(timeout=9000)
        page.mouse.move(1358,918)
        page.evaluate("document.activeElement?.blur()")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(140)
        assert not re.search(r"/Users/|/private/|/var/folders/|file://|https?://",el("body").inner_text())
        assert not errors,errors
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        rect = target.bounding_box()
        assert rect["y"] < 920 and rect["y"] + rect["height"] > 0,(key,rect)
        rects[key] = rect
        regions[key] = {k:v.bounding_box() for k,v in areas.items() if v.count() and v.is_visible()}
        if el("#modal").is_visible():
            regions[key]["dialog"] = el("#modal").bounding_box()
        page.screenshot(path=str(OUT/(key+".png")),animations="disabled",caret="hide")
        for fname,data in (("rects",rects),("regions",regions)):
            (OUT/(fname+".json")).write_text(json.dumps(data,indent=2))
        print(key,rect,flush=True)

    def nav(name):
        el(f'[data-nav="{name}"]').click()
        page.evaluate('window.scrollTo(0,0)')

    def task(kind):
        nav("tasks")
        row = el(f'[data-task="{ids[kind]}"]')
        expect(row).to_have_text(tasks[kind]["title"])
        row.click()
        expect(el("#review")).to_be_visible()
        expect(el(".detail-meta").first).to_contain_text("待人工审核")

    def studio(kind, mode):
        nav(kind)
        chosen = el(f'[data-studio-mode="{mode}"]')
        chosen.click()
        expect(chosen).to_have_attribute("aria-pressed","true")
        el("#studio-title").fill(tasks[kind]["title"])
        purpose = el("#studio-purpose")
        purpose.fill(tasks[kind]["purpose"])
        el("[data-studio-source]").check()
        if kind=="project":
            el("#studio-acceptance").fill("缺少负责人时，不能提交。补齐后，按姓名能查到这条待办。")
            el("[data-studio-use]").fill("核对首版范围、暂缓项和验收条件。")
        page.evaluate('window.scrollTo(0,0)')
        shot(kind,chosen,title=el("#studio-title"),goal=purpose,source=el(".studio-source"),
             modes=el(".studio-modes"),acceptance=el("#studio-acceptance"),nav=el(f'[data-nav="{kind}"]'))

    page.goto(url)
    item=el("[data-source]")
    expect(item).to_have_count(1)
    expect(item).to_contain_text("周五项目复盘会")
    shot("home",item, row=item.locator("xpath=ancestor::tr").first,
         library=el(".library"), menu=el("nav"))
    item.click()
    source=el(".segment pre").first
    expect(source).to_contain_text(QUOTE)
    center(source)
    shot("source",source,title=el(".detail-title"),action=el("#create-task"),project=el("#source-project"))
    nav("tasks")
    expect(el("[data-task]")).to_have_count(3)
    shot("tasks",el("[data-task]").first,**{k:el(f'[data-task="{v}"]') for k,v in ids.items()},
         rows=el("tbody").first)
    studio("knowledge","sop")
    task("knowledge")
    card=el(".claim").filter(has_text=QUOTE).first
    center(card)
    link=card.locator(".cite-link")
    shot("kcard",link,card=card,quote=card.locator("blockquote"),claim=card.locator("p").first)
    link.click()
    mark=el(".proof mark")
    expect(mark).to_have_text(QUOTE)
    shot("proof",mark,excerpt=el(".proof-context"),close=el("#proof-close"))
    el("#proof-close").click()
    steps=el(".steps li")
    center(steps.nth(1) if steps.count()>1 else steps.first)
    shot("sop",steps.first,title=el(".section-title").filter(has_text="SOP").first,
         steps=el(".steps").first,**{f"step{i+1}":li for i,li in enumerate(steps.all())})
    studio("project","plan")
    task("project")
    intro=el(".pr-intro")
    plan=el(".pr-section").filter(has_text="目标方案与实施路线")
    center(plan.locator(".pr-fields>div").first)
    shot("scope",plan.locator("dd").first,intro=intro,plan=plan,summary=intro.locator("p"))
    req=el(".pr-section").filter(has_text="需求与验收")
    req.locator("summary").click()
    case=el(".pr-test").filter(has_text="负责人").first
    expect(case).to_be_visible()
    center(case)
    shot("test",case,heading=req.locator("summary"),expected=case.locator("dd").last,
         first=el(".pr-test").first,second=el(".pr-test").nth(1))
    nav("enterprise")
    el('button[data-level="L3"]').click()
    choice=el('[data-choice="R09"]')
    choice.click()
    el("#enterprise-purpose").fill(tasks["enterprise"]["purpose"])
    page.evaluate('window.scrollTo(0,0)')
    shot("enterprise",choice,goal=el("#enterprise-purpose"),level=el('button[data-level="L3"]'),
         brief=el("#brief-head"),source=el("#enterprise-sources"),nav=el('[data-nav="enterprise"]'))
    task("enterprise")
    asset=el(".capability-asset").first
    fields=asset.locator(":scope > .asset-fields > div")
    print("fields",fields.all_inner_texts(),flush=True)
    center(asset.locator("h3").first)
    shot("decision",asset.locator("h3").first,asset=asset,**{f"field{i+1}":f for i,f in enumerate(fields.all())})
    selected=fields.filter(has_text="换人不改期").first
    if not selected.count():
        selected=fields.filter(has_text="交期").first
    center(selected)
    shot("rule",selected,asset=asset,**{f"field{i+1}":f for i,f in enumerate(fields.all())})
    center(el("#review"))
    el("#review").click()
    el("#review-note").fill("复盘演练。组内换人由组长安排，影响客户交期须先由项目负责人确认。")
    el("#review-confirm").check()
    shot("review",el("#approve"),note=el("#review-note"),confirm=el("#review-confirm"))
    el("#approve").click()
    expect(el("#export")).to_be_visible()
    center(el("#export"))
    shot("approved",el("#export"),status=el(".detail-meta").first,title=el(".detail-title"))
    el("#export").click()
    links=el(".file-links a")
    md=links.filter(has_text="capabilities.md")
    shot("export",md,links=el(".file-links"),sop=links.filter(has_text="SOP.md"),skill=links.filter(has_text="SKILL.md"))
    with page.expect_download() as saved:
        md.click()
    assert "交期" in saved.value.path().read_text()
    el("#close-modal").click()
    nav("assets")
    asset_row=el(".shelf-row").first
    shot("assets",asset_row,title=asset_row.locator("h3"),result=el("#asset-results"))
    page.close()
    sheet(rects)
    print(f"PASS: {len(rects)} states, three views, exact quote, simulated approval and capability download.")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        data=Path(tmp)/"meeting"
        ids=build(data)
        with Server(("127.0.0.1",0),data) as server:
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                browser=pw.chromium.launch(channel="chrome")
                record(browser,server,ids)
                browser.close()
                assert len(server.store.list_sources())==1 and len(server.store.list_tasks())==3
                assert server.store.get_task(ids["enterprise"])["status"]=="EXPORTED"
            finally:
                server.shutdown()
                thread.join()
