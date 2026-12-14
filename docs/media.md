# Optional local media extraction · 本机图片识别与语音转写

DistillDesk works without media packages. You can import a file and add your own transcript. Media processing runs on your machine, while installing packages and obtaining weights may require network access. No model weights ship in this repository.

图片识字和语音转写都可选。没有安装时，仍然可以导入原件、手工补录文字。下面的命令适用于 macOS 和 Linux，在仓库根目录执行。安装依赖和准备模型需要单独操作，工作台不会自行下载 Whisper 模型。

## 1. 选择需要的功能

建议使用 Python 3.11 创建独立环境，两种功能可共用。只安装你要使用的部分。

```sh
python3.11 -m venv .media-venv
```

### 图片 OCR

```sh
.media-venv/bin/python -m pip install -r requirements-media.txt
```

图片识字使用 RapidOCR，不需要 FFmpeg。Linux 上遇到图形运行库缺失时，请按报错补装对应的系统库。

### 语音转写 ASR

1. 安装 FFmpeg，并检查 `ffmpeg -version` 和 `ffprobe -version`。视频抽帧也需要这两个工具。
2. 在独立环境安装语音引擎。

```sh
.media-venv/bin/python -m pip install 'faster-whisper==1.2.1'
```

3. 自行准备一个完整的 [faster-whisper 模型目录](https://github.com/SYSTRAN/faster-whisper#model-conversion)，例如 [small 模型](https://huggingface.co/Systran/faster-whisper-small/tree/main)。核对模型许可和来源，将整个目录放在仓库外。仅有一个权重文件不足以转写。
4. 指定你已准备好的目录，再从同一个终端启动服务。

```sh
export DISTILL_WHISPER_MODEL="$HOME/models/faster-whisper-small"
python3 server.py
```

默认查找 `~/.local/share/distilldesk/models/small/`。指定绝对路径时只使用该目录。指定简短名称如 `medium` 时会在同一个 `models/` 目录下查找对应子目录。简短名称的模型在执行时失败且本地已准备好 `small` 时，可重试一次，日志会记录降级。模型缺失时不会自动下载。

引擎启动前检查 `model.bin`、`config.json` 和 `tokenizer.json`，并强制启用本地模式。预检只确认文件存在，不能证明模型完整或转写准确。

## 2. 检查配置

重启服务使环境变量生效。可在仓库根目录独立检查，命令不需要启动服务或读取业务资料。

```sh
python3 -c 'from distill.media import capabilities; c = capabilities(); print({k: c[k]["probe_status"] for k in ("asr", "ocr")})'
```

| 检查结果 | 处理方式 |
| --- | --- |
| `detected` | 已检测到依赖。先用一张清晰图片或一段短录音检查文字。 |
| `missing` | 检查依赖是否安装在同一解释器内。 |
| `missing_media_tools` | 检查 FFmpeg、FFprobe 的路径和执行权限。 |
| `missing_model` | 检查模型目录及分词器文件。 |
| `timeout` / `error` | 检查虚拟环境和本机负载。探测超时时仍可尝试运行实际任务。 |

### 可选设置

| 环境变量 | 默认值或用途 |
| --- | --- |
| `DISTILL_MEDIA_PYTHON` | 优先使用仓库内 `.media-venv/bin/python`，否则使用启动服务的解释器。 |
| `DISTILL_WHISPER_PYTHON` | 指定独立转写解释器，默认与 OCR 解释器相同。 |
| `DISTILL_FFMPEG`、`DISTILL_FFPROBE` | 默认从 `PATH` 查找，也可直接设置为可执行文件的绝对路径。 |
| `DISTILL_WHISPER_LANGUAGE` | 默认 `auto`，明确为中文时可设为 `zh`。 |
| `DISTILL_MEDIA_TIMEOUT` | 单次转写或图片 OCR 的超时秒数，默认 `3600`。 |
| `DISTILL_VIDEO_OCR_MAX_FRAMES` | 视频 OCR 最多抽取的帧数，默认 `12`。 |

静音视频可以只用 FFmpeg 和 OCR。带音轨的视频先转写语音，再按配置抽帧识字。抽帧只反映画面中的部分文字。引用前请核对人名、数字、断句和时间点。原始资料、提取文件与本机环境报告可能包含私人信息，请勿直接附到公开问题或提交中。
