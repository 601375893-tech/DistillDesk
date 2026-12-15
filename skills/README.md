# 蒸馏器的 13 套 Codex Skill · DistillDesk skills

从工作台下载或复制完整的 **Codex 任务包**。先核对内容是否允许分享。仅把必要的脱敏材料提供给你选择的模型。每套 Skill 可以独立复制，工作台本身不会自动安装或调用模型。

## 10 个任务专用 Skill

按输出选择，在新会话附上对应类型的任务包。应用和离线指南可直接复制完整调用语。只需要一种方法时，点该模板的单独下载按钮。

| 任务 | 调用名 | 预期交付 |
| --- | --- | --- |
| 把书里的一句话试一周 | [`$distilldesk-book-action`](distilldesk-book-action/SKILL.md) | 七天行动表、复盘决策 |
| 把师傅的口述写成岗位 SOP | [`$distilldesk-voice-sop`](distilldesk-voice-sop/SKILL.md) | 岗位 SOP、例外与交接单 |
| 拆解参考片，写自己的分镜 | [`$distilldesk-video-structure`](distilldesk-video-structure/SKILL.md) | 镜头证据表、原创分镜脚本 |
| 把重复操作做成可测试的 Skill | [`$distilldesk-workflow-skill`](distilldesk-workflow-skill/SKILL.md) | Skill 规格、测试样例、Agent 权限表 |
| 哪些步骤交给 Agent，哪一步必须人接手？ | [`$distilldesk-agent-handoff`](distilldesk-agent-handoff/SKILL.md) | 人机分工表、重试上限、接管清单 |
| 把一场需求会收敛成首版方案 | [`$distilldesk-idea-mvp`](distilldesk-idea-mvp/SKILL.md) | 首版范围、暂缓清单、验收用例 |
| 把参考截图拆成自己的产品需求 | [`$distilldesk-reference-prd`](distilldesk-reference-prd/SKILL.md) | 交互状态表、原创需求、原型任务书 |
| 从异常反馈推到最小改动与回退 | [`$distilldesk-change-check`](distilldesk-change-check/SKILL.md) | 现状链路、定位实验、回归与回退方案 |
| 已有系统到底跑到了哪一步？ | [`$distilldesk-system-map`](distilldesk-system-map/SKILL.md) | 业务流程图、组件调用图、证据缺口清单 |
| 从会议分歧提炼决策规则 | [`$distilldesk-decision-log`](distilldesk-decision-log/SKILL.md) | 取舍表、重议条件与复盘问题 |

## 3 个通用 Skill

当资料跨越多个主题时，按任务包类型选择。

| 选择 | 任务包里的识别标记 | 调用示例 |
| --- | --- | --- |
| [知识蒸馏 · Knowledge](distilldesk-knowledge/SKILL.md) | `cards`、`sop`、`skill`、`agent`，没有企业扩展 | `请用 $distilldesk-knowledge 核对这份课程包，生成给新同事执行的操作步骤和失败分支。` |
| [企业能力蒸馏 · Enterprise](distilldesk-enterprise/SKILL.md) | `enterprise.v1`、`capability_category` | `请用 $distilldesk-enterprise 根据任务包还原售后升级条件，保留例外和待访谈的问题。` |
| [项目蒸馏 · Project](distilldesk-project/SKILL.md) | `project.v1` 及 `plan / A / B / C` 之一 | `请用 $distilldesk-project 按包内模式梳理导出功能。请把未核实的运行状态单列。` |

**Quick start.** Read the selected `SKILL.md`, copy its entire folder into `~/.codex/skills/` and open a fresh session. Mention `$distilldesk-knowledge`, `$distilldesk-enterprise` or `$distilldesk-project` with a matching packet you can share. Review the returned JSON against its original task. Example data is fictional. The optional offline checker below needs the source tree, Python 3.11+ and no model.

## 只安装需要的一套

在仓库根目录运行以下命令。若使用工作台下载的 Skill 压缩包，请进入解压后的目录并把 `"skills/$name"` 改成 `"$name"`。保留已有同名目录，避免覆盖自定义版本。

```sh
name=distilldesk-knowledge
dest="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$dest" && (
  if [ -e "$dest/$name" ] || [ -L "$dest/$name" ]; then
    echo "Already present, kept unchanged"
  else
    cp -R "skills/$name" "$dest/"
  fi
)
```

开启新会话，输入表中的调用示例并附上任务包。如需其他技能，修改 `name` 后分别执行。也可以直接阅读所选 `SKILL.md` 后使用其中的步骤。

## 自检与回填

在 **完整源码仓库** 根目录可运行以下命令。第一条命令在临时目录生成虚构输入，覆盖知识任务、13 个企业类别和 4 个项目模式。第二条命令需要把两个路径改成自己下载的任务包和本次 JSON 结果。

```sh
python3 -B skills/test_check_result.py
python3 -B skills/check_result.py /path/to/codex-task.md /path/to/result.json
```

有示例工作区时，还可以用 `python3 -B skills/check_result.py .demo/knowledge.md examples/knowledge.json` 练习。虚构资料和手写样例只展示操作方法，不能用来证明真实业务结论。

离线助手仅解析原始 Markdown 包与 UTF-8 JSON，复用工作台预检函数，不连接网络、不读取本地数据库。结果上限 8 MiB。遇到手改格式、片段分隔符歧义或新版导出格式，请回工作台预检。`OK` 仅代表格式与包内引文匹配，无法识别被改写的任务包、确认任务是否仍接收结果，或证明结论合理。

最后回到原任务核对版本与证据，分别检查原话是否被断章取义、例外是否缺失、拟议动作是否有授权。项目和企业任务采用本地交接时，使用当前版本指定的 `result.json`，保留已有文件。人工确认后再提交或批准。
