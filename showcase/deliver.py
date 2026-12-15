"""Assemble the local learning folder. Run only on reviewed repository sources."""
import argparse
import hashlib
import html
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from distill import Store, __version__
from community import field, kits
from community.resources import NAMES, skill_pack

MD = MarkdownIt("commonmark", {"html": False}).enable("table")
ESC = html.escape
SAMPLES = ROOT / "community/field/folder"
FOOT = f'<footer>DistillDesk　·　{__version__}　离线指南　 /　示范结果需人工核对</footer>'
CSS = """
*{box-sizing:border-box}body{font:16px/1.8 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;color:#173736;margin:0;background:#f5f6f2}
main{max-width:1160px;padding:36px 32px;margin:auto}
a{color:#17685e;text-underline-offset:4px}header{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:26px}
header b{font:bold 28px Georgia}header nav{gap:16px;font-size:15px}header span,footer{color:#597671;font-size:14px}
section,article{padding:28px;background:#fff;border:1px solid #d9e3dc;border-radius:14px;margin-bottom:16px;overflow-wrap:anywhere;min-width:0}
article{max-width:900px;margin:0 auto}h1,h2,h3{line-height:1.4;margin:.36em 0}h1{font:700 clamp(28px,4.4vw,48px)/1.35 "Songti SC",serif}h2{margin-top:30px;font-size:23px}h3{font-size:20px}p{margin:.65em 0}small{color:#397368}footer{text-align:center;margin-top:36px}
.hero{background:#103f3b;color:#fff9ee;padding:33px 34px;display:grid;gap:20px;grid-template-columns:1fr 1.15fr;align-items:center;border-radius:15px}
.hero h1{font-size:clamp(32px,4vw,44px)}.hero small {color:#bff1dd}.hero a{color:#ffdf87}
video{width:100%;border-radius:9px;box-shadow:0 6px 22px #0c242f55;background:#0d3332}nav{display:flex;flex-wrap:wrap;gap:19px}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 16px}
button{font:inherit;cursor:pointer;background:#156556;color:white;border-radius:6px;padding:6px 15px;border:0}
textarea{display:block;width:100%;font:inherit;font-size:15px;color:#123835;padding:12px;border:1px solid #bdcfc8;border-radius:5px;margin:10px 0;resize:vertical}
summary{cursor:pointer;color:#19665c;font-weight:600}details{margin:11px 0}pre,code{white-space:pre-wrap;word-break:break-word;font-size:.94em;background:#f4f5ef}
pre{padding:12px;border-radius:7px}table{border-collapse:collapse;display:block;overflow:auto;margin:20px 0}td,th{padding:10px;border:1px solid #cddbdb;min-width:115px;text-align:left}th{background:#e8f2ed}
blockquote{font-size:1em;border-left:4px solid #299685;margin:10px 0;padding:10px 18px;background:#eef6f2}
[hidden]{display:none!important}
.filter{background:#103f3b;color:#fff9ee;padding:24px 30px;border:0}
.filter h1{font-size:clamp(27px,3.5vw,39px);margin:0}
.filter p{color:#cde9de;font-size:15px;margin:6px 0 18px}
.controls{display:grid;grid-template-columns:minmax(0,1fr) repeat(2,auto);gap:10px}
.controls>*{background:#fffef9;border:none;min-width:0;color:#123835;font:inherit;border-radius:7px;padding:10px 12px}
.controls select{cursor:pointer}
.tools,.row{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.tools{font-size:15px;color:#526b62}.tools button{color:#215e55;background:none;padding:2px 0;text-decoration:underline;text-underline-offset:4px}
.track h2{margin-top:19px;margin-bottom:14px}.track h2 small{font:500 14px system-ui;padding-left:12px}
.kit{padding:20px 23px;align-self:start}.kit h3{margin:6px 0 12px;font-size:21px}
.kit small{font-size:13px;letter-spacing:.03em}.kit .row{font-size:15px}
.kit dl{display:grid;grid-template-columns:44px minmax(0,1fr);gap:6px;margin:0 0 14px;font-size:15px}
.kit dt{color:#56726a}.kit dd{margin:0}
.kit .skill{border-top:1px solid #e5ece7;padding-top:12px}
.kit details{margin:13px 0 0}.kit summary{border-radius:6px;background:#edf5f0;padding:7px 12px;font-size:15px}
.kit label{display:block;font-size:14px;color:#56726a;margin-top:12px}
.kit textarea{margin-top:5px}.kit button{font-size:14px}
:focus-visible{outline:3px solid #c98227;outline-offset:3px}
@media(max-width:760px){main{padding:20px 14px}.grid,.hero{grid-template-columns:1fr}section,article,.hero{padding:18px}header b{font-size:25px}
header{margin-bottom:15px}.controls{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.controls input{grid-column:1/-1}.controls select{font-size:15px;padding-inline:6px}
.kit{padding:17px}.kit h3{font-size:19px}.hero>*{min-width:0}.hero{overflow-wrap:anywhere}}
@media print{body{background:white}button,nav,video,header{display:none}article{border:none;padding:0}}
"""
COPY = """document.querySelectorAll('[data-copy]').forEach(button=>button.onclick=async()=>{
 const box=button.previousElementSibling.querySelector('textarea');
 box.focus();
 box.select();
 try{await navigator.clipboard.writeText(box.value);button.textContent='已复制'}
 catch{button.textContent=document.execCommand('copy')?'已复制':'已选中，请按 ⌘C'}
 setTimeout(()=>button.textContent=button.dataset.copy,2200);
});
const query=document.querySelector('#search'), family=document.querySelector('#family');
const material=document.querySelector('#material');
const cards=[...document.querySelectorAll('.kit')];
function filter(){
 const words=query.value.toLowerCase().trim().split(/\\s+/);
 let count=0;
 for(const card of cards){
   const hide=(family.value && family.value!==card.dataset.kind) ||
              (material.value && !card.dataset.materials.split('、').includes(material.value)) ||
              !words.every(word=>card.dataset.key.includes(word));
   card.hidden=Boolean(hide);
   if(!hide)count++;
 }
 for(const block of document.querySelectorAll('.track')){
   const total=block.querySelectorAll('.kit:not([hidden])').length;
   block.hidden=!total;
   block.querySelector('small').textContent=total+' 项';
 }
 document.querySelector('#count').textContent=count?'找到 '+count+' 个模板':'没有匹配项，试试换个关键词或清除筛选。';
}
query.oninput=material.onchange=family.onchange=filter;
document.querySelector('#reset').onclick=()=>{query.value=material.value=family.value='';filter();query.focus()};
filter();"""


def page(title, body, interactive=False):
    script = "<script>"+COPY+"</script>" if interactive else ""
    links = ('<nav><a href="#skills">使用 Skill</a><a href="#cases">实测案例</a>'
             '<a href="#video">60 秒演示</a></nav>') if interactive else ""
    return f"""<!doctype html><html lang="zh-CN"><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; media-src 'self' file:; img-src 'self' file:; base-uri 'none'">
<title>{ESC(title)} · DistillDesk</title><style>{CSS}</style>
<main><header><b>DistillDesk</b>{links}<span>蒸馏器　 /　 {__version__}　 ·　 本机版</span></header>
{body}{FOOT}</main>{script}</html>"""


def article(path, title, intro, markdown):
    path.write_text(page(title, '<article><a href="../00-使用指南.html">← 返回目录</a>'
        + '<p><small>'+ESC(intro)+'</small></p>'+MD.render(markdown)+'</article>'), encoding="utf-8")


def source_zip(out):
    """Archive the recorded Git snapshot only, never private or untracked files."""
    with out.open("xb") as stream:
        subprocess.run(["git", "archive", "--format=zip", f"--prefix=DistillDesk-{__version__}/",
                        "HEAD"], cwd=ROOT, stdout=stream, check=True)


KINDS = {"knowledge": "知识蒸馏", "project": "项目蒸馏", "enterprise": "企业能力蒸馏"}


def kit_card(item, stem):
    skill = ESC(item["skill"])
    kind = KINDS[item["kind"]]
    keywords = " ".join([kind, *(item[key] for key in (
        "title", "summary", "input", "output", "industry", "skill", "materials", "keywords"))]).lower()
    return f"""<section class="kit" data-kind="{ESC(item['kind'])}"
        data-materials="{ESC(item['materials'])}" data-key="{ESC(keywords)}">
        <div class="row"><small>{kind}　/　{ESC(item['industry'])}</small>
        <a href="01-案例与模板/{ESC(stem)}.html">看示范结果 →</a></div>
        <h3>{ESC(item['title'])}</h3>
        <dl><dt>资料</dt><dd>{ESC(item['input'])}</dd><dt>产出</dt><dd>{ESC(item['output'])}</dd></dl>
        <div class="row skill"><code>${skill}</code>
        <a download href="02-Skills/单独取用/{skill}.zip">取用此 Skill ↓</a></div>
        <details><summary>改写模板与复制调用语</summary>
        <label>在蒸馏器里创建任务<textarea rows="5">{ESC(item['template'])}</textarea></label>
        <button data-copy="复制模板">复制模板</button>
        <label>安装 Skill 后，在 Codex 中附上任务包<textarea rows="4">{ESC(item['try_prompt'])}</textarea></label>
        <button data-copy="复制调用语">复制调用语</button></details></section>"""


def library(entries, materials):
    def options(choices):
        return "".join(f'<option value="{ESC(key)}">{ESC(label)}</option>' for key, label in choices.items())

    return f"""<section class="filter" id="templates">
    <h1>社区模板与 Skill 资源库</h1>
    <p>从手头的资料开始，先看示范，再换成自己的内容。下方模板均配有虚构练习，页面改写仅本次有效。</p>
    <div class="controls">
    <input id="search" type="search" aria-label="搜索模板" placeholder="搜书摘、访谈、竞品、验收…">
    <select id="material" aria-label="资料类型"><option value="">全部资料</option>{options({m:m for m in sorted(materials)})}</select>
    <select id="family" aria-label="任务类型"><option value="">全部任务</option>{options(KINDS)}</select>
    </div></section>
    <div class="tools"><span id="count" role="status"></span><button id="reset">清除筛选</button></div>
    <div class="track"><h2>通用任务<small>{len(entries)} 项</small></h2>
    <div class="grid">{"".join(entries)}</div></div>
    <section id="skills"><small>使用 Skill</small><h2>把自己的资料带进来</h2>
    <p>1. 在桌面版按 ⌘2，或通过源码启动示例工作区，在「案例与模板」里练习。回到个人库后，选模板、换资料，创建并下载任务包。</p>
    <p>2. 请先检查「02-Skills」里对应的 SKILL.md，再将所需的整个技能目录复制到 <code>~/.codex/skills/</code>。访达中用 ⇧⌘G 打开目录。已有同名技能时请保留原版。</p>
    <p>3. 在 Codex 新会话中粘贴卡片里的调用语，附上已脱敏、允许分享的任务包。将返回的 JSON 放回原任务预检，核对引文和适用边界后再审核。</p>
    <div class="row"><a download href="02-Skills/DistillDesk-Skills.zip">取用全部 {len(NAMES)} 套 Skill ↓</a>
    <a href="#templates">回到资源库 ↑</a></div></section>"""


def assemble(out, client):
    out.mkdir(parents=True,exist_ok=False)
    cases=out / "01-案例与模板"
    sk=out / "02-Skills"
    back=out / "03-源码与备份"
    for folder in (cases,sk,back):
        folder.mkdir()
    media=ROOT / "dist/meeting"
    shutil.copyfile(media / "DistillDesk-60s.mp4",out / "DistillDesk-60s.mp4")
    shutil.copyfile(media / "DistillDesk-60s.zh.srt",back / "DistillDesk-60s.zh.srt")
    shutil.copyfile(media / "frames/open.png",back / "封面.png")
    shutil.copytree(client / "DistillDesk.app",out / "DistillDesk.app",symlinks=True)
    app_zip,=client.glob("DistillDesk-*-macOS-*.zip")
    shutil.copyfile(app_zip,back / app_zip.name)
    source_zip(back/f"DistillDesk-{__version__}-source.zip")
    (sk/"DistillDesk-Skills.zip").write_bytes(skill_pack())
    with zipfile.ZipFile(sk/"DistillDesk-Skills.zip") as pack:
        pack.extractall(sk)
    shutil.copyfile(ROOT/"skills/README.md",sk/"使用指南.md")
    (back/"桌面版说明.md").write_text((ROOT/"desktop/README.md").read_text().replace("[媒体配置](../docs/media.md)", "源码中的 docs/media.md"))
    shutil.copyfile(ROOT/"LICENSE",back/"LICENSE")
    shutil.copyfile(ROOT/"THIRD_PARTY_NOTICES.md",back/"THIRD_PARTY_NOTICES.md")
    shutil.copytree(SAMPLES/"运动服饰上新演练",cases/"运动服饰上新演练")
    for f in ("SOP.md","result.json"):
        shutil.copyfile(SAMPLES/f,cases/("上新-"+f))
    howto=(SAMPLES/"README.md").read_text().split("界面逻辑可查")[0]
    (cases/"上新-如何体验.md").write_text(howto.replace("](SOP.md)","](上新-SOP.md)").replace("](result.json)","](上新-result.json)"))
    article(cases/"运动服饰上新.html","运动服饰上新",
            "三份原件 · 一项合并任务 · 三条独立引用 · 一次错配拦截",
            (SAMPLES/"SOP.md").read_text())
    singles=sk / "单独取用"
    singles.mkdir()
    for name in NAMES:
        (singles / (name+".zip")).write_bytes(skill_pack(name))
    entries=[]
    materials=set()
    with tempfile.TemporaryDirectory() as tmp:
        for number,item in enumerate([field.catalog_entry()]+kits.catalog()):
            store=Store(Path(tmp)/str(number))
            module=field if not number else kits
            task=module.instantiate(store,item["id"])
            assert task["status"]=="WAITING_REVIEW"
            kind={"project":"项目","knowledge":"知识","enterprise":"企业能力"}[item["kind"]]
            # A title can contain a slash or a question mark. Number cases independently of industry.
            title = re.sub(r'[/\\:*?"<>|#%]', "·", item["title"]).strip()[:60]
            stem = f"{number:02d}-{title}" if number else "开源软件"
            path=cases / stem
            path.mkdir()
            (path / "任务模板.txt").write_text(item["template"])
            skill = item["skill"] or "distilldesk-knowledge"
            prompt = item["try_prompt"] or f"${skill} 请根据所附任务包整理发布复核清单，按任务包要求返回 JSON。"
            if skill not in NAMES or "$"+skill not in prompt:
                raise ValueError(f"未匹配 Skill 或缺少调用语 {item['id']}")
            (path / "Skill调用语.txt").write_text(prompt)
            (path / "原文.txt").write_text(item["source_text"])
            (path / "审核要点.txt").write_text(item["review"])
            (path / "任务包.md").write_text(store.task_packet(task["id"]))
            (path / "本例回填.json").write_text(json.dumps(task["result"]["result"],ensure_ascii=False,indent=2))
            store.review_task(task["id"],"approve","仅供教学，隔离库模拟审核和导出",expected_version=1)
            package=store.export_task(task["id"])
            exports=Path(package["path"])
            shutil.copytree(exports,path / "演示导出")
            first="project.md" if kind=="项目" else "SOP.md"
            guide="## 任务模板\n\n"+item["template"]+"\n\n## 复核要点\n\n"+item["review"]
            md="# "+item["title"]+"\n\n"+item["summary"]+"\n\n"+guide
            md+="\n\n## 配套 Skill 调用语\n\n    "+prompt.replace("\n","\n    ")
            md+="\n\n## 来源材料\n\n"+item["source_text"].replace("\n","  \n")
            report=(exports/first).read_text()
            if first=="SOP.md":
                report=report.replace("Status: candidate_untested", "候选方法 · 仍需实践验证")
                for old,new in [("Trigger: ","触发条件　"),("## Inputs","## 准备材料"),("## Steps","## 操作步骤"),
                                ("Actor: ","**执行人**　"),("Action: ","**动作**　"),("Check: ","**检查**　"),
                                ("Failure handling: ","**异常处理**　"),("## Acceptance","## 验收方式")]:
                    report=report.replace(old,new)
                report=report.replace("\n   **","  \n   **")
            md+="\n\n"+report.replace("<br>\n", "  \n")
            if kind=="企业能力":
                md+="\n\n"+(exports/"capabilities.md").read_text()
            # project.md already includes the relevant chain, specification and acceptance sections.
            article(cases/(stem+".html"),item["title"],("虚构练习" if number else "真实发布证据")+" · 示范回填和模拟审核",md)
            if number:
                entries.append(kit_card(item, stem))
                materials.update(filter(None, item["materials"].split("、")))
    body=library(entries, materials)+"""
    <div class="hero" id="video">
    <div><small>60 秒演示　/　0.10.0</small><h2>一份会议纪要，三种成果</h2>
    <p>会开完了，谁来跟进？用同一份复盘纪要，看看知识蒸馏如何整理行动清单，项目蒸馏如何明确首版范围和验收用例，企业能力蒸馏如何记录谁能决定改期。案例为虚构演练，结果预填，审核为模拟操作。</p>
    <a href="#templates">回到资源库 ↑</a></div>
    <video controls playsinline preload="metadata" poster="03-源码与备份/封面.png" src="DistillDesk-60s.mp4"></video></div>
    <h2 id="cases">两次实际操作</h2><div class="grid">
    <section><small>文件夹导入　/　运动服饰演练</small><h3>三份原件，合成一个上新任务</h3>
    <p>实测三条引文分别指向商品单、仓库记录、交接要求。错误引用被拦截。款号和库存均为虚构。</p>
    <p>在「资料库 → 导入资料 → 选择文件夹」中选择「01-案例与模板」里的「运动服饰上新演练」。</p>
    <a href="01-案例与模板/运动服饰上新.html">阅读新员工检查单 →</a></section>
    <section><small>实测案例　/　开源发布复核</small><h3>公开下载包和源码一致吗？</h3>
    <p>四份资料串起标签、校验值、文件比对和测试配置。实测 108 份文件一致。是否通过测试还需查看运行记录。</p>
    <p>打开「案例与模板 → 查看实测案例 → 打开案例任务」，点知识卡上的「核对原文」。</p>
    <a href="01-案例与模板/开源软件.html">阅读来源和发布清单 →</a></section></div>
    <section><h3>保存与复核</h3>
    <p>在桌面应用按 ⌘D 查看资料目录。退出应用后再备份。⌘B 可以在默认浏览器中继续操作，应用退出后该临时地址失效。</p>
    <p>各示例目录中的回填文件和导出物来自隔离演练库。仅限配套任务包使用，不能直接拿其他库的编号回填。示范未调用模型、未安装技能、未发布商品。</p>
    <p>桌面版适配 macOS 13 及以上的 Apple 芯片 Mac，内置文本型 PDF 解析。图片和录音需要另配识别环境。应用采用本地临时签名，未经 Apple 公证。</p></section>"""
    (out/"00-使用指南.html").write_text(page("模板与 Skill 资源库",body,True),encoding="utf-8")
    for p in out.rglob("*"):
        if not p.is_file() or "DistillDesk.app" in p.parts or p.suffix not in {".md",".json",".txt",".html"}:
            continue
        raw=p.read_text()
        if "/Users/" in raw or "/private/var/" in raw or "/private/tmp/" in raw:
            raise ValueError(f"Unexpected personal path in {p}")
    hashes=[]
    for p in sorted(out.rglob("*")):
        if p.suffix in {".zip",".mp4",".srt",".html",".png"} and "DistillDesk.app" not in p.parts:
            hashes.append(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.relative_to(out).as_posix())
    (out/"SHA256SUMS.txt").write_text("\n".join(hashes)+"\n")


if __name__ == "__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("directory",type=Path)
    args.add_argument("--client",type=Path,default=ROOT/"dist/mac")
    opts=args.parse_args()
    assemble(opts.directory,opts.client)
