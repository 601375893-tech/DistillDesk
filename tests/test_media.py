import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from distill import media
from scripts import media_worker


class MediaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        env = mock.patch.dict(os.environ, {"DISTILL_WHISPER_MODEL": "small", "DISTILL_VIDEO_OCR_MAX_FRAMES": "12"})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def test_asr_extract_writes_timestamped_evidence_and_artifacts(self):
        source = self.root / "clip.mp4"
        source.write_bytes(b"fake")
        out = self.root / "out"
        probe = {"streams": [{"codec_type": "audio"}], "format": {"duration": "3.0"}}

        def fake_run(cmd, timeout):
            result_path = Path(cmd[cmd.index("--json-output") + 1])
            result_path.parent.mkdir(parents=True, exist_ok=True)
            result_path.write_text(
                json.dumps(
                    {
                        "engine": {"version": "1.2.1"},
                        "segments": [{"id": 0, "start": 0, "end": 1.25, "text": "真实转写"}],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (result_path.parent / "transcript.txt").write_text("[00:00:00.000 --> 00:00:01.250] 真实转写\n", encoding="utf-8")
            (result_path.parent / "transcript.srt").write_text("1\n00:00:00,000 --> 00:00:01,250\n真实转写\n", encoding="utf-8")
            return mock.Mock(stdout="")

        with mock.patch.object(media, "capabilities", return_value={"asr": {"available": True}, "ocr": {"available": False, "note": "no ocr"}}), \
                mock.patch.object(media, "_probe_media", return_value=probe), \
                mock.patch.object(media, "_run_checked", side_effect=fake_run):
            result = media.extract(source, out)

        self.assertEqual(result["method"], "asr_transcript")
        self.assertIn("[00:00:00.000 --> 00:00:01.250] 真实转写", result["text"])
        self.assertEqual(result["engine"]["model"], "small")
        self.assertTrue((out / "environment.json").exists())
        self.assertEqual(result["video_frame_ocr"]["coverage"]["type"], "sampled_video_frames")

    def test_video_frame_ocr_enters_evidence_text(self):
        source = self.root / "clip.mp4"
        source.write_bytes(b"fake")
        out = self.root / "out"
        out.mkdir()
        ocr_text = out / "video_frame_ocr.txt"
        ocr_text.write_text("[video_ocr 10.000s frame=frame_0002.png] 字幕证据\n", encoding="utf-8")
        probe = {"streams": [{"codec_type": "audio"}], "format": {"duration": "12.0"}}

        def fake_run(cmd, timeout):
            result_path = Path(cmd[cmd.index("--json-output") + 1])
            result_path.write_text(
                json.dumps(
                    {
                        "engine": {"version": "1.2.1"},
                        "segments": [{"id": 0, "start": 0, "end": 1, "text": "音轨证据"}],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            return mock.Mock(stdout="")

        with mock.patch.object(media, "capabilities", return_value={"asr": {"available": True}, "ocr": {"available": True}}), \
                mock.patch.object(media, "_probe_media", return_value=probe), \
                mock.patch.object(media, "_run_checked", side_effect=fake_run), \
                mock.patch.object(media, "_extract_video_frame_ocr", return_value={
                    "available": True,
                    "coverage": {"type": "sampled_video_frames"},
                    "artifacts": {"json": str(out / "video_frame_ocr.json"), "text": str(ocr_text)},
                    "item_count": 1,
                }):
            result = media.extract(source, out)
        self.assertIn("[video_frame_ocr_sampled]", result["text"])
        self.assertIn("字幕证据", result["text"])

    def test_asr_rejects_video_without_audio_stream(self):
        source = self.root / "silent.mp4"
        source.write_bytes(b"fake")
        frame_json = self.root / "out" / "video_frame_ocr.json"
        frame_txt = self.root / "out" / "video_frame_ocr.txt"
        with mock.patch.object(media, "capabilities", return_value={"asr": {"available": True}, "ocr": {"available": True}}), \
                mock.patch.object(media, "_probe_media", return_value={"streams": [{"codec_type": "video"}]}), \
                mock.patch.object(media, "_extract_video_frame_ocr", return_value={
                    "available": False,
                    "coverage": {},
                    "artifacts": {"json": str(frame_json), "text": str(frame_txt)},
                }):
            with self.assertRaisesRegex(media.MediaExtractionError, "抽帧OCR也没有取得"):
                media.extract(source, self.root / "out")

    def test_silent_video_can_use_sampled_frame_ocr(self):
        source = self.root / "slides.mp4"
        source.write_bytes(b"fake")
        out = self.root / "out"
        out.mkdir()
        frame_txt = out / "video_frame_ocr.txt"
        frame_txt.write_text("[sampled_frame frame_0001.png] 幻灯片文字\n", encoding="utf-8")
        frame_json = out / "video_frame_ocr.json"
        frame_json.write_text("{}", encoding="utf-8")
        with mock.patch.object(media, "capabilities", return_value={"asr": {"available": True}, "ocr": {"available": True}}), \
                mock.patch.object(media, "_probe_media", return_value={"streams": [{"codec_type": "video"}], "format": {}}), \
                mock.patch.object(media, "_extract_video_frame_ocr", return_value={
                    "available": True,
                    "coverage": {"type": "sampled_video_frames"},
                    "artifacts": {"json": str(frame_json), "text": str(frame_txt)},
                    "item_count": 1,
                }):
            result = media.extract(source, out)
        self.assertEqual(result["method"], "ocr")
        self.assertIn("幻灯片文字", result["text"])
        self.assertFalse(result["media"]["audio_stream_present"])

    def test_silent_video_ocr_does_not_require_asr_available(self):
        source = self.root / "slides.mp4"
        source.write_bytes(b"fake")
        out = self.root / "out"
        out.mkdir()
        frame_txt = out / "video_frame_ocr.txt"
        frame_txt.write_text("[video_ocr 0.000s frame=frame_0001.png] 静音字幕\n", encoding="utf-8")
        frame_json = out / "video_frame_ocr.json"
        frame_json.write_text("{}", encoding="utf-8")
        with mock.patch.object(media, "capabilities", return_value={"asr": {"available": False}, "ocr": {"available": True}}), \
                mock.patch.object(media, "_probe_media", return_value={"streams": [{"codec_type": "video"}], "format": {}}), \
                mock.patch.object(media, "_extract_video_frame_ocr", return_value={
                    "available": True,
                    "coverage": {"type": "sampled_video_frames"},
                    "artifacts": {"json": str(frame_json), "text": str(frame_txt)},
                    "item_count": 1,
                }):
            result = media.extract(source, out)
        self.assertEqual(result["method"], "ocr")
        self.assertIn("静音字幕", result["text"])

    def test_sampling_covers_long_recordings_and_excludes_end_of_stream(self):
        self.assertEqual(media._sample_times(3600), [float(i * 300) for i in range(12)])
        self.assertEqual(media._sample_times(20), [0.0, 10.0])
        self.assertEqual(media._sample_times(15), [0.0, 10.0])
        with mock.patch.dict(os.environ, {"DISTILL_VIDEO_OCR_MAX_FRAMES": "3"}):
            self.assertEqual(media._sample_times(60), [0.0, 20.0, 40.0])

    def test_partial_video_ocr_keeps_text_from_frames_before_and_after_failure(self):
        (self.root / "ffprobe.json").write_text('{"format":{"duration":"35"}}')

        def run(cmd, timeout):
            if "--json-output" not in cmd:
                if cmd[cmd.index("-ss") + 1] == "10.0":
                    raise media.MediaExtractionError("模拟抽帧超时")
                Path(cmd[-1]).touch()
            else:
                outfile = Path(cmd[cmd.index("--json-output") + 1])
                if "frame_0004" in str(outfile):
                    outfile.write_text('{"items":[null]}')
                else:
                    outfile.write_text('{"items":[{"text":"画面文字"}]}')

        with mock.patch.object(media, "_run_checked", side_effect=run):
            result = media._extract_video_frame_ocr(self.root / "clip.mp4", self.root, {"ocr": {"available": True}})

        self.assertTrue(result["available"])
        self.assertEqual(result["coverage"]["failed_times_seconds"], [10.0, 30.0])
        self.assertEqual(result["coverage"]["completed_times_seconds"], [0.0, 20.0])
        self.assertEqual(result["item_count"], 2)
        text = Path(result["artifacts"]["text"]).read_text()
        self.assertIn("0.000s frame=frame_0001", text)
        self.assertIn("20.000s frame=frame_0003", text)
        self.assertNotIn("模拟抽帧超时", text)
        self.assertIn("模拟抽帧超时", Path(result["artifacts"]["json"]).read_text())

    def test_module_probe_uses_worker_interpreter_without_importing_model(self):
        python = Path(sys.executable)
        self.assertEqual(media._module_status(python, "json"), "detected")
        self.assertEqual(media._module_status(python, "distillation_missing_example"), "missing")
        with mock.patch.object(media.subprocess, "run", side_effect=subprocess.TimeoutExpired("python", 10)) as run:
            self.assertEqual(media._module_status(python, "faster_whisper"), "timeout")
            command = run.call_args.args[0]
            self.assertEqual(command[0], str(python))
            self.assertIn("-I", command)
            self.assertIn("-B", command)  # probes must leave signed application resources intact
            self.assertIn("find_spec", command[command.index("-c") + 1])

    def test_binary_discovery_honors_path_and_override_with_spaces(self):
        binary = self.root / "ffmpeg"
        override = self.root / "custom binary"
        for path in [binary, override]:
            path.touch(mode=0o755)
        with mock.patch.dict(os.environ, {"PATH": str(self.root)}, clear=True):
            self.assertEqual(media._executable("DISTILL_FFMPEG", "ffmpeg"), binary)
            os.environ["DISTILL_FFMPEG"] = str(override)
            self.assertEqual(media._executable("DISTILL_FFMPEG", "ffmpeg"), override)

    def test_missing_local_model_disables_only_speech(self):
        with mock.patch.object(media, "_module_status", return_value="detected"), \
                mock.patch.object(media, "_first_line", return_value="version"), \
                mock.patch.object(media.shutil, "which", return_value="present"), \
                mock.patch.dict(os.environ, {"DISTILL_WHISPER_MODEL": str(self.root)}):
            caps = media.capabilities()
            self.assertTrue(caps["ocr"]["available"])
            self.assertFalse(caps["asr"]["available"])
            self.assertEqual(caps["asr"]["probe_status"], "missing_model")
            audio = self.root / "clip.wav"
            audio.touch()
            with self.assertRaisesRegex(media.MediaExtractionError, "DISTILL_WHISPER_MODEL"):
                media.extract(audio, self.root / "output")

    def test_worker_rejects_missing_tokenizer_before_loading_whisper(self):
        for name in ["model.bin", "config.json"]:
            (self.root / name).touch()
        with mock.patch.dict(sys.modules, {"faster_whisper": None}):
            with self.assertRaisesRegex(FileNotFoundError, "tokenizer.json"):
                media_worker.run_asr(types.SimpleNamespace(model=str(self.root)))

    def test_worker_uses_local_model_path_and_forces_hub_offline(self):
        model = self.root / ".local" / "share" / "distilldesk" / "models" / "small"
        model.mkdir(parents=True)
        for name in ["model.bin", "config.json", "tokenizer.json"]:
            (model / name).touch()
        engine = mock.Mock(__version__="test")
        engine.WhisperModel.return_value.transcribe.return_value = ([], types.SimpleNamespace())
        args = types.SimpleNamespace(model="small", source=self.root / "clip.wav", output_dir=self.root,
                                     json_output=self.root / "data.json", device="cpu", compute_type="int8",
                                     language="auto", beam_size=5, word_timestamps=True, initial_prompt=None)
        with mock.patch.dict(os.environ, {"HOME": str(self.root), "HF_HUB_OFFLINE": "0"}), \
                mock.patch.dict(sys.modules, {"faster_whisper": engine}):
            self.assertEqual(media_worker.run_asr(args), 0)
            self.assertEqual(os.environ["HF_HUB_OFFLINE"], "1")
            engine.WhisperModel.assert_called_once_with(str(model), device="cpu", compute_type="int8",
                                                        local_files_only=True)

    def test_probe_timeout_still_allows_real_worker_attempt(self):
        for ext, key in [("jpg", "ocr"), ("wav", "asr")]:
            with self.subTest(key):
                source = self.root / ("clip." + ext)
                source.touch()
                caps = {key: {"available": False, "probe_status": "timeout"}}
                with mock.patch.object(media, "capabilities", return_value=caps), \
                        mock.patch.object(media, "_probe_media", return_value={"streams": [{"codec_type": "audio"}]}), \
                        mock.patch.object(media, "_run_checked", side_effect=media.MediaExtractionError("worker reached")):
                    with self.assertRaisesRegex(media.MediaExtractionError, "worker reached"):
                        media.extract(source, self.root / key)

    def test_asr_rejects_empty_worker_transcript(self):
        source = self.root / "empty.mp3"
        source.write_bytes(b"fake")

        def fake_run(cmd, timeout):
            result_path = Path(cmd[cmd.index("--json-output") + 1])
            result_path.parent.mkdir(parents=True, exist_ok=True)
            result_path.write_text(json.dumps({"engine": {"version": "x"}, "segments": []}), encoding="utf-8")
            return mock.Mock(stdout="")

        with mock.patch.object(media, "capabilities", return_value={"asr": {"available": True}}), \
                mock.patch.object(media, "_probe_media", return_value={"streams": [{"codec_type": "audio"}]}), \
                mock.patch.object(media, "_run_checked", side_effect=fake_run):
            with self.assertRaisesRegex(media.MediaExtractionError, "没有得到有效文字片段"):
                media.extract(source, self.root / "out")

    def test_asr_falls_back_to_small_when_default_model_fails(self):
        source = self.root / "clip.mp4"
        source.write_bytes(b"fake")
        out = self.root / "out"
        probe = {"streams": [{"codec_type": "audio"}], "format": {"duration": "3.0"}}
        seen_models = []

        def fake_run(cmd, timeout):
            model = cmd[cmd.index("--model") + 1]
            seen_models.append(model)
            if model == "medium":
                raise media.MediaExtractionError("medium cache incomplete")
            result_path = Path(cmd[cmd.index("--json-output") + 1])
            result_path.parent.mkdir(parents=True, exist_ok=True)
            result_path.write_text(
                json.dumps(
                    {
                        "engine": {"version": "1.2.1"},
                        "segments": [{"id": 0, "start": 0, "end": 1, "text": "small ok"}],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            return mock.Mock(stdout="")

        with mock.patch.dict(os.environ, {"DISTILL_WHISPER_MODEL": "medium"}), \
                mock.patch.object(media, "model_present", return_value=True), \
                mock.patch.object(media, "capabilities", return_value={"asr": {"available": True}, "ocr": {"available": False}}), \
                mock.patch.object(media, "_probe_media", return_value=probe), \
                mock.patch.object(media, "_run_checked", side_effect=fake_run):
            result = media.extract(source, out)

        self.assertEqual(seen_models, ["medium", "small"])
        self.assertEqual(result["engine"]["model"], "small")
        self.assertEqual(result["warnings"][0]["type"], "model_fallback")

    def test_explicit_model_path_never_silently_switches_to_another_model(self):
        with mock.patch.object(media, "model_present", return_value=True), \
                mock.patch.object(media, "_run_checked", side_effect=media.MediaExtractionError("failed")) as run:
            with self.assertRaisesRegex(media.MediaExtractionError, "failed"):
                media._run_asr_with_fallback(self.root / "clip.wav", self.root, self.root / "data.json",
                                             str(self.root / "model"), "auto", None, 60)
            self.assertEqual(run.call_count, 1)

    def test_tail_error_keeps_final_message(self):
        text = "\n".join(["Traceback header"] + [f"frame {i}" for i in range(30)] + ["RuntimeError: final cause"])
        self.assertIn("RuntimeError: final cause", media._tail_error(text))

    def test_ocr_rejects_when_engine_missing(self):
        source = self.root / "image.png"
        source.write_bytes(b"fake")
        caps = {"ocr": {"available": False, "note": "未发现可用本地OCR引擎"}}
        with mock.patch.object(media, "capabilities", return_value=caps):
            with self.assertRaisesRegex(media.MediaExtractionError, "未发现可用本地OCR引擎"):
                media.extract(source, self.root / "out")

    def test_ocr_extract_uses_structured_worker_output(self):
        source = self.root / "image.png"
        source.write_bytes(b"fake")

        def fake_run(cmd, timeout):
            result_path = Path(cmd[cmd.index("--json-output") + 1])
            result_path.parent.mkdir(parents=True, exist_ok=True)
            result_path.write_text(
                json.dumps(
                    {
                        "engine": {"version": "1.4.4"},
                        "items": [{"text": "图中文字", "score": 0.9, "box": []}],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (result_path.parent / "ocr.txt").write_text("图中文字\n", encoding="utf-8")
            return mock.Mock(stdout="")

        with mock.patch.object(media, "capabilities", return_value={"ocr": {"available": True}}), \
                mock.patch.object(media, "_run_checked", side_effect=fake_run):
            result = media.extract(source, self.root / "out")

        self.assertEqual(result["method"], "ocr")
        self.assertEqual(result["text"], "图中文字")
        self.assertEqual(result["engine"]["name"], "rapidocr-onnxruntime")

    def test_extensions_match_store_media_suffixes(self):
        from distill.core import MEDIA_SUFFIXES

        self.assertTrue(media.AUDIO_EXTENSIONS | media.VIDEO_EXTENSIONS | media.IMAGE_EXTENSIONS <= MEDIA_SUFFIXES)
        self.assertIn(".avi", media.VIDEO_EXTENSIONS)
        self.assertIn(".gif", media.IMAGE_EXTENSIONS)


if __name__ == "__main__":
    unittest.main()
