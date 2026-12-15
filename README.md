<p align="center"><img src="docs/images/distilldesk.svg" alt="DistillDesk · 蒸馏器 — From source notes to reviewable skills" width="100%"></p>

<p align="center"><b>把一组资料变成能执行的步骤。点一下结论，就能回到当时的原文。</b></p>
<p align="center">Local-first knowledge workbench for traceable SOPs, agent skills and project briefs.</p>
<p align="center"><a href="README.en.md">English</a> · <a href="docs/demo.md">示例拆解</a> · <a href="docs/capabilities.md">13 种业务场景</a> · <a href="CONTRIBUTING.md">参与开发</a> · <a href="LICENSE">MIT</a></p>

## 一份会议纪要，三种成果

周五才发现，三个人都以为别人会交方案。把[这份复盘纪要](showcase/meeting/minutes.txt)放进蒸馏器，同一段原话可以回答三个不同的问题。

| 要解决的问题 | 入口 | 可交给团队的成果 |
| --- | --- | --- |
| 下次散会前要确认什么？ | [知识蒸馏](community/README.md#知识蒸馏) | 行动清单，写清谁负责、何时交、交什么 |
| 跟进看板第一版做什么？ | [项目蒸馏](community/README.md#项目蒸馏) | 首版范围和验收用例，例如未填负责人时应阻止提交 |
| 临时换人或改期，谁来决定？ | [企业能力蒸馏](community/README.md#企业能力蒸馏) | 决策规则，区分组内换人与变更客户交期的确认权限 |

[![一份会议纪要，三种成果。点击下载 60 秒中文演示](docs/images/meeting.png)](https://github.com/601375893-tech/DistillDesk/releases/download/v0.10.0/DistillDesk-60s.mp4)

[下载 60 秒演示](https://github.com/601375893-tech/DistillDesk/releases/download/v0.10.0/DistillDesk-60s.mp4) · [字幕](https://github.com/601375893-tech/DistillDesk/releases/download/v0.10.0/DistillDesk-60s.zh.srt) · [查看原文和三份示例结果](showcase/README.md)

## 从 v0.10.0 开始

- **先看效果**　[下载离线教学包](https://github.com/601375893-tech/DistillDesk/releases/download/v0.10.0/DistillDesk-0.10.0-Guide.zip)，解压后打开 `00-使用指南.html`。看示范、改模板、复制调用语，无需启动服务。
- **在本机使用**　[下载与版本说明](https://github.com/601375893-tech/DistillDesk/releases/tag/v0.10.0) · [Apple 芯片 Mac 桌面版说明](desktop/README.md)。桌面构建需 macOS 13+，采用本地签名，未经 Apple 公证。macOS 或 Linux 也可按下方步骤运行源码。
- **带自己的资料**　在「案例与模板」按资料或目标搜索。10 个通用模板配有 10 套专用 Skill，另有 3 套通用 Skill。[查看调用方法](skills/README.md) · [下载全部 13 套](https://github.com/601375893-tech/DistillDesk/releases/download/v0.10.0/DistillDesk-Skills.zip)

演示使用虚构资料和预填结果。实际使用时，自己编写结果或将脱敏任务包交给选定的模型，回填后核对引文再审核。应用不会自动把资料发给模型。

## 先试一个问题

用户说「三篇笔记只导出了一篇」。可以直接把它写成「程序删除了两篇」吗？

打开演示，你会看到一次错误引用被拦截。再对照用户来信和复现记录，筛选开启时导出一篇、清除后导出三篇。维护者可以据此写出排查步骤，产品团队也能据此设计导出前的提示。两个任务共用资料，各自保留证据和审核记录。

### 一条命令运行示例

需要 macOS 或 Linux 和 Python 3.11 及以上版本。若已解压 [v0.10.0 源码包](https://github.com/601375893-tech/DistillDesk/releases/download/v0.10.0/DistillDesk-0.10.0.zip)，在项目目录执行最后一行即可。

```sh
git clone https://github.com/601375893-tech/DistillDesk.git
cd DistillDesk
python3 server.py --demo
```

进入 [本机示例工作区](http://127.0.0.1:8796/#tasks)，打开 **从反馈到复现**，点击知识卡片下的 **核对原文**。示例使用虚构材料与手写结果，无需 API 密钥、模型或 Node.js。首次启动会生成独立的 `.demo/`，再次运行会保留之前的修改。

![在知识卡片中打开锁定版本，逐字核实高亮的引文](docs/images/evidence.png)

终端按 `Ctrl+C` 停止演示。使用自己的资料时，运行 `python3 server.py`，进入 [个人资料库](http://127.0.0.1:8796/)。若端口占用，加 `--port 0` 并打开终端显示的地址。

## 三个入口，共用一份资料库

| 当你想做什么 | 打开 | 审核后能带走什么 |
| --- | --- | --- |
| 把书、课程和访谈里的方法教给同事 | 知识蒸馏 | [知识卡片](docs/images/cards.png)、SOP、`SKILL.md`、`AGENT.md` |
| 从需求出发规划项目，弄清已有系统或设计改进 | [项目蒸馏](docs/images/project.png) | 现状、调用关系、目标方案、验收用例、任务书，按模式组合 |
| 把团队经验整理成可复核的规则 | [企业能力蒸馏](docs/capabilities.md) | 13 类业务场景的候选资产、边界、例外、转人工条件及试用记录 |

同一文件夹内的多份材料可以合成一个任务，每个文件仍有独立出处。项目蒸馏提供 **项目规划、只读梳理、对标制作、先查再改** 四种模式。还没有参考材料时，写下需求也能开始。需求稿只能说明目标，不能单独证明系统已经运行。

## 用自己的资料做一次蒸馏

1. **导入并核对。** 支持文本、Markdown、DOCX、文件夹、公开网页及手工转写。文本型 PDF 可选装 `pypdf`。图片、录音和视频可配置[本地识别](docs/media.md)，也可以先补录关键文字。付费、登录限制或动态网页可能无法提取。
2. **描述用途。** 勾选材料，写清谁在什么场景使用。比如「让新同事根据三份售后记录，判断哪些订单必须转主管」。任务会锁定证据版本。
3. **交给模型或人工整理。** 复制或下载任务包，把允许分享的内容交给 Codex 或其他可以按模板返回 JSON 的工具。也可以手工填写。工作台不会自动向模型发送材料。[查看样例回填](examples/knowledge.json)。
4. **回填、审核、导出。** 核对逐字引文与上下文。引文匹配只能证明这句话出现在材料里，结论是否成立仍要人判断。可以退回修订并保留旧版。导出不会自动安装技能、运行 Agent 或修改目标项目。

<details>
<summary><b>查看同一批资料如何用来升级项目</b></summary>

![选择先查再改，逐份标注参考用途并定义验收场景](docs/images/project.png)

规划与改造任务把证据编号、需求编号、用例编号串在一起。用例默认标为「未执行」。现状梳理提供 Mermaid 业务图和组件图源码。详见[离线案例](docs/demo.md)和[项目结果 JSON](examples/project.json)。
</details>

## 数据放在哪里

- 默认保存在本机 `data/`。可用 `--data /path/to/workspace` 指定专用目录。一个目录同时只开一个服务。停止服务后备份整个目录，包含数据库、原件、交接和导出。
- 工作台仅监听 `127.0.0.1`，按单用户设计。没有公网登录、租户隔离或内置磁盘加密。不要把端口暴露到网络。
- 主动解析链接会访问对应站点、跳转地址和可用字幕。手动分享任务包、日志或导出文件前应检查其中的原文、链接和标识信息。见[隐私与安全](SECURITY.md)。

## 参与改进

欢迎带着能复现的例子来。最有帮助的是一份虚构输入、一条预期引文，以及你希望系统接受或拦截的结果。

[开发与测试](CONTRIBUTING.md) · [提交问题](https://github.com/601375893-tech/DistillDesk/issues/new/choose) · [版本记录](CHANGELOG.md) · [第三方许可](THIRD_PARTY_NOTICES.md)
