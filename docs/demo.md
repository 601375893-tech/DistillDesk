# 为什么三篇笔记只导出了一篇？

[English quick start](#english-quick-start)

读书会成员说，明明有三篇笔记，导出的文件里却只有一篇。维护者应该怎么回复？产品团队又该改什么？

这个离线示例使用虚构的「折页笔记」项目，演示同一批材料如何支持两种交付。一份给接单的志愿者，一份给负责产品设计的人。所有原文和回填都是手写样例，导入、引文校验、版本记录和文件导出均使用工作台的实际代码。无需安装依赖、下载权重或配置 API 密钥。

## 先看结果

在仓库根目录运行以下命令。

```sh
python3 scripts/demo.py
```

脚本会在独立的 `.demo/` 目录内完成整个演示。可以直接打开 `.demo/exports/task-1-v1-export-triage/SOP.md`，也可以继续启动工作台。

```sh
python3 server.py --data .demo --port 8796
```

打开[蒸馏任务](http://127.0.0.1:8796/#tasks)。按 `Ctrl+C` 停止服务。

| 任务 | 现在能看什么 | 建议你检查什么 |
| --- | --- | --- |
| 从反馈到复现 · 导出问题排查 SOP | 三张知识卡、排查步骤和候选规范，已模拟审核并导出 | 第二张卡引用了用户哪句话？这句话能否证明每篇内容都完整？ |
| 导出前，让用户看清选择范围 | 项目规划，停在待人工审核 | 从用例 T02 追到需求 R02 和引用 E03。哪项是产品建议？哪项有实际观察记录？ |

## 回到原文

1. [维护者手册](../examples/notes/01-triage.md)要求记录版本、筛选条件、预期和实际条数。
2. [用户来信](../examples/notes/02-feedback.md)说明清除筛选后仍能看到三篇笔记。仅凭这句话，无法确定每篇内容是否完整。
3. [排查记录](../examples/notes/03-replay.md)用相同的三篇合成笔记对比两次操作。保留筛选时导出一篇，清除后导出三篇。结论只适用于这组样例。
4. [设计草案](../examples/notes/04-design.md)建议在写入前显示「待讨论 · 1 / 3 篇」。方案中的用例尚未执行。

脚本在提交前故意试填了一句不存在的引文「程序已经删除了两篇笔记。」。预检拒绝了这句话，随后才提交[知识样例](../examples/knowledge.json)。你可以在[项目样例](../examples/project.json)里试着复制整段 JSON，在第二项任务中点击「回填修订版」，把第一条 `quote` 改成上述错误引文，然后点「预检引文」。关闭对话框即可保留原版本。

预检能查出引文与指定片段不一致。即使引文逐字相符，结论是否成立仍由人判断。样例里的编号对应这次新建的演示库，其他任务应使用自己的来源和片段编号。

## 文件在哪里

| 路径 | 内容 |
| --- | --- |
| `.demo/knowledge.md` 和 `.demo/project.md` | 两份回填前的任务包，包含锁定材料和对应结果格式 |
| `.demo/exports/task-1-v1-export-triage/knowledge.md` | 来源、内容哈希、引文、应用场景和限制 |
| 同一导出目录中的 `SOP.md` | 接单、对照、复核的具体动作和异常处理 |
| `skill/SKILL.md` 和 `agent/AGENT.md` | 候选规范，未安装技能或启动代理 |
| `manifest.json` | 文件清单、校验值和来源版本 |

重复运行只保留已有演示及修改，不重置数据库。脚本拒绝写入其他已存在的目录。若想从头试一次，指定一个尚不存在的新目录即可。两条命令要使用同一个路径。

```sh
python3 scripts/demo.py --data ../distilldesk-sandbox
python3 server.py --data ../distilldesk-sandbox --port 8796
```

演示目录包含数据库、原件以及可能带本机路径的导出清单。分享时可直接引用仓库中的 [examples](../examples/) 文件，避免上传自己的工作目录。

## English quick start

From the repository root, run the following commands with Python 3. No model, network connection, API key or third-party package is needed to generate the demo.

```sh
python3 scripts/demo.py
python3 server.py --data .demo --port 8796
```

Open [Tasks](http://127.0.0.1:8796/#tasks). The Chinese-language example follows a fictional bug report where a filter explains why only one of three notes was exported.

- Task 1 uses a simulated review and writes real Markdown files under `.demo/exports/task-1-v1-export-triage/`. The Skill and Agent are specifications only.
- Task 2 leaves a proposed export preview awaiting your review. Follow test T02 to requirement R02 and evidence E03. No product tests have run.

The script first rejects a fabricated quote, then validates the two hand-written responses. Repeating it leaves your edits intact. To start again, pass the same fresh directory to both commands with `--data`. Stop the server with `Ctrl+C`.
