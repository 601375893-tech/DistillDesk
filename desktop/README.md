# DistillDesk 桌面版 · 0.10.0

双击 **DistillDesk.app** 打开个人资料库。桌面应用包含原生 macOS 窗口、内置 CPython 3.12.13（python-build-standalone 20260414）、本地页面和 pypdf 6.10.2。无需终端、浏览器、Node 或 API 密钥即可试用。当前成品适用于 Apple 芯片 Mac，编译目标为 macOS 13 及以上。仅做了本机临时签名，未使用 Developer ID 或 Apple 公证。macOS 可能阻止启动。遇到这种情况，可以使用[源码启动步骤](../README.md#一条命令运行示例)。

[下载 v0.10.0](https://github.com/601375893-tech/DistillDesk/releases/tag/v0.10.0) · [运行时及第三方许可](../THIRD_PARTY_NOTICES.md)

## 第一次使用

1. 选「工作区 → 示例工作区」或按 ⌘2。想做实际工作时用 ⌘1 返回个人资料库。
2. 打开「案例与模板」，选择「查看实测案例 → 打开案例任务」。这会把四份资料和待审草稿写入当前库。点击卡片中的「核对原文」对照高亮引文。重复打开保留旧任务，不会重置审核意见。
3. 处理自己的资料时，按资料和交付物选择模板，点「用我的资料套用」。替换方括号内的内容，核对已选来源、旧稿及适用场景。工作台支持任务包和手工回填，不会自动把资料发给模型。
4. 审核后可导出文件。选择「工作区 → 在访达中显示资料目录」或 ⌘D 查看当前库，导出位于 `exports/`。⌘B 打开当前工作区的浏览器页面。浏览器使用同一临时服务，关闭桌面窗口后该地址会失效。

个人资料保存在 `~/Library/Application Support/DistillDesk/data/`，示例保存在同级 `demo/`。请退出应用后备份整个 DistillDesk 资料目录。工作台每次在本机选择空闲端口，独立于源码版的 `data/` 和 `.demo/`。如果工作区被占用，先关闭正在使用同一目录的程序再重新打开。不要覆盖无法识别的旧库。

文本型 PDF 可直接解析，扫描页、加密文件和音视频可能需要额外的识别环境或手工补录。见[媒体配置](../docs/media.md)。如遇原生文件选择器兼容性问题，可用 ⌘B 在浏览器执行相同操作。

## 本地构建与检查

使用 Xcode Command Line Tools、匹配本机架构的独立 CPython 3.12（python-build-standalone 布局，含 BUILD 文件及动态库）。可用 `uv python dir` 查找已有运行时。使用全新、无私有文件的解释器目录。构建过程离线，不自动安装环境。构建 Python 已有 pypdf 6.10.2 时可加 `--pdf`。Swift 与系统默认 SDK 不匹配时，可加 `--sdk` 指定本机匹配的 SDK。

```sh
python3 desktop/build.py --python-root /path/to/standalone-python --out dist/mac --check --pdf
python3 desktop/check_bundle.py dist/mac/DistillDesk-0.10.0-macOS-arm64.zip
```

`--check` 在临时库开启两个隐藏的 WebKit 窗口，检查对应工作区、页面、实测案例与原文引用。第二条命令解压到带空格和中文的临时路径，校验运行前后签名、示例、全套及单个 Skill 和文本型 PDF（如已打包）。脚本只用于自己构建并信任的文件。

**Build notes.** Run the two commands above on macOS with a clean relocatable CPython 3.12 prefix, matching Swift SDK and optionally pypdf 6.10.2. The resulting local build uses an ad hoc signature. The bundle includes the CPython license in `python/lib/python3.12/LICENSE.txt` and the optional PDF library license in `app/pypdf/LICENSE`. Do a separate third-party runtime license and signing review before redistributing binaries.
