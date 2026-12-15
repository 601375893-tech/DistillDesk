# 一份会议纪要，三种成果

[下载 60 秒视频](https://github.com/601375893-tech/DistillDesk/releases/download/v0.10.0/DistillDesk-60s.mp4) · [中文字幕](https://github.com/601375893-tech/DistillDesk/releases/download/v0.10.0/DistillDesk-60s.zh.srt)

60 秒看看蒸馏器 DistillDesk 的三个模块如何处理同一份[项目复盘纪要](meeting/minutes.txt)。会议中约好周五交方案，到了周五，三个人都以为别人会跟进。

| 时间 | 这次复盘能留下什么 |
| --- | --- |
| 00–08 秒 | 资料库里只有一份纪要。先读清原文，再把三个不同的问题交给相应的模块。 |
| 08–22 秒 | **知识蒸馏**把经验写成散会前的行动清单。点开知识卡核对原话，再问清谁负责、何时交、交什么，并请负责人复述。 |
| 22–36 秒 | **项目蒸馏**划定跟进看板首版范围。先做登记和查询，把自动提醒留到后续。演示一条可检查的验收用例，若负责人为空，预期阻止提交。 |
| 36–50 秒 | **企业能力蒸馏**写清决策条件。组内换人且交期不变，由组长安排。影响客户交期时，需先请项目负责人确认。经模拟审核后，在能力资产库查看规则。 |
| 50–60 秒 | 回看三份成果。行动清单可以照着做，项目方案说明如何验收，决策规则写清例外由谁确认。 |

## 画面与案例

本片剪辑自本地应用的真实界面截图，后期加入引导光标、强调线、镜头移动和成果摘编。拍摄使用临时库和本机回环服务。三项任务分别绑定同一份虚构纪要，示例结果预先编写，保留原文引用。片中“小林”为演练填入的示例负责人。项目用例保持未执行，企业规则只在临时库模拟审核。影片没有接入业务系统或运行在线模型。

可以查看[行动清单](meeting/knowledge.json)、[项目范围与验收](meeting/project.json)和[决策规则](meeting/enterprise.json)。运行 `python3 showcase/meeting_demo.py --data dist/meeting-practice` 可将三项任务写入一个全新练习库，全部停在待审核。目标目录必须尚不存在。

## 重建本片

从仓库根目录运行。需要 macOS 系统字体、Chrome、Python 3、Playwright、NumPy、Pillow、OpenCV 和带 libx264 的 FFmpeg。先按[桌面版说明](../desktop/README.md)构建客户端，图标路径按实际构建目录调整。打包指南另需 markdown-it-py。

音乐由 `meeting_score.py` 原创合成。中文旁白在独立的 Python 3.12 环境中用 sherpa-onnx 2.0.4 和 Kokoro v1.1 中文声线 0 合成。将[中文语音模型](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-int8-multi-lang-v1_1.tar.bz2)解压到 `dist/reel10/alternates/`，保留原始目录和许可证。若已有该模型与语音环境，可以直接复用。模型、原始音频与截图留在构建目录。

下列命令重建截图、混音、字幕和封面，请先备份已有成品。合成器会复用已有的分句录音，修改台词后请先移走相应的 `dist/meeting/voice/` 分句。视频默认拒绝覆盖，另存可用 `--file 新文件名.mp4`。

```sh
mkdir -p dist/meeting/icon
iconutil -c iconset dist/mac10/DistillDesk.app/Contents/Resources/AppIcon.icns -o dist/meeting/icon/AppIcon.iconset
python3 showcase/record_meeting.py
python3 showcase/meeting_score.py
dist/reel10/venv/bin/python showcase/meeting_audio.py --synth
python3 showcase/meeting_audio.py
python3 showcase/meeting_film.py --preview
python3 showcase/meeting_film.py
ffprobe -v error -show_streams -show_format dist/meeting/DistillDesk-60s.mp4
ffmpeg -v error -xerror -i dist/meeting/DistillDesk-60s.mp4 -map 0:v:0 -map 0:a:0 -f null -
```

`dist/meeting/` 下的成片为 1920 × 1080、30 fps、H.264、AAC 48 kHz 立体声。影片已烧录中文字幕，另附 `DistillDesk-60s.zh.srt`。`frames/open.png` 为无字幕封面，`preview.jpg` 为分镜总览。

## 本机教学包

先检查 `git status --short -uall`。源码包仅归档当前 Git 提交，在仓库中构建时请核对提交和工作目录一致。确认没有私有材料后，用 `python3 showcase/deliver.py dist/local-kit --client dist/mac10` 组装，再用 `python3 showcase/verify_guide.py dist/local-kit` 检查链接、示例回填、技能包和三种屏宽。组装不访问个人资料库，也不会上传至 GitHub。

上一版样衣访谈的 `record_voice_sop.py`、`reel_music.py`、`reel_narration.py`、`reel.py` 以及更早的 `capture.py`、`score.py`、`film.py` 保留作参考。
