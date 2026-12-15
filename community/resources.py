"""Package only curated, self-contained skills. No user data or configuration."""
import io
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ("distilldesk-knowledge", "distilldesk-enterprise", "distilldesk-project")
NAMES = BASE + tuple("distilldesk-" + code for code in (
    "book-action", "voice-sop", "video-structure", "workflow-skill", "agent-handoff",
    "idea-mvp", "reference-prd", "change-check", "system-map", "decision-log",
))


def skill_pack(name=None):
    """Return all approved skills, or a single approved skill, as a portable ZIP."""
    if name is not None and name not in NAMES:
        raise ValueError("未找到该 Skill")
    from .kits import catalog
    names = NAMES if name is None else (name,)
    lines = ["DistillDesk · 蒸馏器", "",
             "1. 先阅读所选技能的 SKILL.md。把整个技能目录复制到 ~/.codex/skills/，请保留已有同名版本。",
             "2. 在蒸馏器选模板，换成自己的资料，创建任务并下载任务包。分享前检查授权和脱敏范围。",
             "3. 打开 Codex 新会话，附上任务包，复制下方对应的调用语。将 JSON 放回原任务预检，核对引文后再审核。",
             "压缩包不会自动安装技能或发送资料。未安装时，也可以把 SKILL.md 作为操作说明阅读。",
             "Read SKILL.md, copy the chosen folder to ~/.codex/skills/ and start a new session. "
             "Use only approved material. Validate the result against its original task before review."]
    examples = {kit["skill"]: kit for kit in catalog()}
    basic = dict(zip(BASE, ("知识蒸馏", "企业能力蒸馏", "项目蒸馏")))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as bundle:
        for key in names:
            for rel in ("SKILL.md", "agents/openai.yaml"):
                file = ROOT / "skills" / key / rel
                bundle.writestr(f"{key}/{rel}", file.read_bytes())
            if key in basic:
                lines.extend(["", basic[key], f"请用 ${key} 按所附任务包的要求整理并返回 JSON。"])
            else:
                kit = examples[key]
                lines.extend(["", f"{kit['input']} → {kit['output']}", kit["try_prompt"]])
        bundle.writestr("LICENSE", (ROOT / "LICENSE").read_bytes())
        bundle.writestr("使用说明.txt", "\n".join(lines) + "\n")
    return out.getvalue()
