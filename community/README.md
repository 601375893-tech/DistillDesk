# 社区模板与 Skill 资源库

先看你想拿到什么。同一段会议录音，如果要交给新人照着做，选「岗位 SOP」。如果要弄清负责人为什么推迟立项，选「决策规则」。如果要决定产品第一版保留哪些功能，选「首版方案」。

10 个通用任务模板都有相应的 Skill、可替换的任务问题、虚构原文、逐字引文、示范回填和复核要点。**配套 Skill** 用于蒸馏同类材料。**审核导出的 Skill** 则描述这次提炼出的具体业务动作。例如用 `$distilldesk-voice-sop` 整理样衣管理员访谈，示例产物是样衣借出与归还核对流程。

[使用方法](#两种用法) · [Skill 指南](../skills/README.md) · [贡献案例](#贡献一个新案例) · [English](#english-quick-start)

资料可以先在同一文件夹内整理，再合为一项任务。核对每份原文的版本和引用。录音只有转写或视频只有截图时，无法看到的部分保留待核。下载和套用不会自动安装技能或调用模型。

## 知识蒸馏

| 任务与示例 | 资料 | 期望产出 | 配套 Skill |
| --- | --- | --- | --- |
| [把书里的一句话试一周](kits/11-book-action.json) | 书摘、课程讲义、工作笔记 | 七天行动表、复盘决策 | [book-action](../skills/distilldesk-book-action/SKILL.md) |
| [把师傅的口述写成岗位 SOP](kits/12-voice-sop.json) | 对话录音、访谈转写、带教笔记 | 岗位 SOP、例外与交接单 | [voice-sop](../skills/distilldesk-voice-sop/SKILL.md) |
| [拆解参考片，写自己的分镜](kits/13-video-structure.json) | 视频片段、截图组、字幕与拍摄简报 | 镜头证据表、原创分镜脚本 | [video-structure](../skills/distilldesk-video-structure/SKILL.md) |
| [把重复操作做成可测试的 Skill](kits/14-workflow-skill.json) | 操作笔记、聊天记录、流程示例 | Skill 规格、测试样例、Agent 权限表 | [workflow-skill](../skills/distilldesk-workflow-skill/SKILL.md) |
| [哪些步骤交给 Agent，哪一步必须人接手？](kits/15-agent-handoff.json) | 岗位分工、工具权限表、失败记录 | 人机分工表、重试上限、接管清单 | [agent-handoff](../skills/distilldesk-agent-handoff/SKILL.md) |

## 项目蒸馏

| 任务与示例 | 资料 | 期望产出 | 配套 Skill |
| --- | --- | --- | --- |
| [把一场需求会收敛成首版方案](kits/21-idea-mvp.json) | 需求会议、零散想法、用户反馈 | 首版范围、暂缓清单、验收用例 | [idea-mvp](../skills/distilldesk-idea-mvp/SKILL.md) |
| [把参考截图拆成自己的产品需求](kits/22-reference-prd.json) | 产品截图、网页摘录、录屏标注 | 交互状态表、原创需求、原型任务书 | [reference-prd](../skills/distilldesk-reference-prd/SKILL.md) |
| [从异常反馈推到最小改动与回退](kits/23-change-check.json) | 异常反馈、操作日志、版本记录、导出文件 | 现状链路、定位实验、回归与回退方案 | [change-check](../skills/distilldesk-change-check/SKILL.md) |
| [已有系统到底跑到了哪一步？](kits/24-system-map.json) | 项目说明、代码片段、运行日志与交付物 | 业务流程图、组件调用图、证据缺口清单 | [system-map](../skills/distilldesk-system-map/SKILL.md) |

## 企业能力蒸馏

| 任务与示例 | 资料 | 期望产出 | 配套 Skill |
| --- | --- | --- | --- |
| [从会议分歧提炼决策规则](kits/30-decision-log.json) | 会议纪要、决策录音、后续记录 | 取舍表、重议条件与复盘问题 | [decision-log](../skills/distilldesk-decision-log/SKILL.md) |

## 独立演练

[开源发布包核对](field/README.md)使用四份可复查的发布记录。[运动服饰上新文件夹演练](field/folder/README.md)用三份虚构原件检验合并和引用。

## 两种用法

**看完整示范。** 打开工作台「案例与模板」，选中一张卡片，展开「查看案例原文」。点「打开案例任务」会向当前资料库写入样例和一份待审核任务。只想练习时，先进入独立的演示工作区。再点同一个案例会回到原任务，保留改动和退回意见。任务已进回收站时请先还原。

**换成自己的材料。** 先导入有权使用、已脱敏的原文。打开模板，替换【方括号】内的岗位、范围和材料名称，点「用我的资料套用」。工作台会带入问题，仍需自己核对所选资料并创建任务。按需用[对应的 Skill](../skills/README.md)整理任务包，或手工回填。打开模拟任务用的是内置示范，编辑模板不会改变示范的原文和结果。

例如，打开「从会议分歧提炼决策规则」，把问题改成「会上为什么决定推迟上线？哪些条件满足后可以重议？」审核时逐条核对会议纪要。会上没有约定的条件，标记为待确认。

## 用源码创建独立练习库

在仓库根目录使用 Python 3.11 或以上版本。第一条命令只接受尚不存在的目标目录，第二条命令会在终端打印本地地址。可在第一条命令末尾加 `--kit decision-log` 只导入一项，或重复 `--kit` 选择多项。

```sh
python3 -m community.kits --data "$HOME/DistillDesk-Practice"
python3 server.py --data "$HOME/DistillDesk-Practice" --port 0
```

## 贡献一个新案例

1. 选一件要做的事、一个会改变判断的反例和一个负责复核的岗位。使用自己创作的虚构资料，在 `source_text` 明写「虚构」，不要提交真实客户、内部文档、截图或密钥。可公开核实的实测案例请单独说明来源、许可、复验步骤和适用范围。
2. 在 [kits](kits/) 中复制同类 JSON。取唯一、稳定的 `id` 和文件名，避免覆盖原案例。按用途填写 `kind`、`title`、`industry`、`summary`、`purpose`、`template` 和 `review`。知识模板指定 `direction`，企业任务补 `category`，项目任务补 `mode`、`brief`。填写 `input`、`output`、`materials`（用顿号分隔）、`keywords`、`track`（填 `general`）、`skill` 和含调用名的 `try_prompt`。在 `skills/distilldesk-<id>` 提供技能和界面信息，核对 `resources.py` 的白名单、案例数量断言及桌面打包校验。
3. 按任务包格式手写 `result`。每条 `quote` 须能在单个片段中逐字唯一定位。不要填本机的来源、版本、片段编号或定位符，导入时由 [kits.py](kits.py) 在当前库绑定。项目验收用例保持「未执行」，用你自己的证据说明何时该退回。
4. 从仓库根目录运行以下检查。在拉取请求中附上案例要解决的问题、反例、预期导出文件及测试结果。遵循[社区贡献指南](../CONTRIBUTING.md)。

```sh
python3 -m unittest discover -s tests -p 'test_community.py' -v
```

## English quick start

Ten templates cover knowledge, project planning and team decisions. Each includes a dedicated skill, fictional source text, an editable prompt, a hand-written draft and review questions. For a real, reproducible example, see [the release archive comparison](field/README.md).

- In **案例与模板** (Cases & templates), choose a card. **打开案例任务** adds a sample to the current workspace for review. Reopening it keeps the original task and its review history.
- Choose **用我的资料套用** to reuse only the question. Replace bracketed fields, check your own sources, then create a fresh task. A matching quote alone cannot establish that a conclusion is true.
- To try all exercises offline, run `python3 -m community.kits --data "$HOME/DistillDesk-Practice"` from the repository root with Python 3.11+. Choose a new folder. Run the server command printed by the script. No model, network or approval is needed to generate drafts.
- To contribute, adapt a JSON file in [kits](kits/). Mark the input as fictional, use a new stable ID, supply a counterexample and omit local database identifiers. The importer resolves each quote against pinned text. Test imports, review and exports using the command above. Keep private material out of your pull request.
