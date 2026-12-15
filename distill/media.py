"""Local media text extraction adapters.

This module only produces evidence text from local files. Diagnostics and tool
metadata are persisted as artifacts, but they are never returned as evidence.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from scripts.media_worker import model_present


AUDIO_EXTENSIONS = {".aac", ".flac", ".m4a", ".mp3", ".wav"}
VIDEO_EXTENSIONS = {".avi", ".mkv", ".mov", ".mp4", ".webm"}
IMAGE_EXTENSIONS = {".bmp", ".gif", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = "small"
DEFAULT_TIMEOUT_SECONDS = 60 * 60


def _executable(variable: str, default: str | Path) -> Path:
    name = os.path.expanduser(os.environ.get(variable) or str(default))
    # Preserve venv symlinks. Resolving the interpreter path would escape the venv.
    return Path(shutil.which(name) or name)


_venv = PROJECT_ROOT / ".media-venv" / "bin" / "python"
MEDIA_VENV_PYTHON = _executable("DISTILL_MEDIA_PYTHON", _venv if _venv.is_file() else sys.executable)
WHISPER_PYTHON = _executable("DISTILL_WHISPER_PYTHON", MEDIA_VENV_PYTHON)
FFMPEG = _executable("DISTILL_FFMPEG", "ffmpeg")
FFPROBE = _executable("DISTILL_FFPROBE", "ffprobe")


class MediaExtractionError(RuntimeError):
    """Raised when a local extractor cannot produce usable evidence text."""


def capabilities() -> dict[str, Any]:
    whisper = _module_status(WHISPER_PYTHON, "faster_whisper")
    rapidocr = _module_status(MEDIA_VENV_PYTHON, "rapidocr_onnxruntime")
    model = os.environ.get("DISTILL_WHISPER_MODEL") or DEFAULT_MODEL
    ffmpeg = shutil.which(str(FFMPEG)) is not None
    ffprobe = shutil.which(str(FFPROBE)) is not None
    if not ffmpeg or not ffprobe:
        whisper = "missing_media_tools"
    elif whisper in {"detected", "timeout"} and not model_present(model):
        whisper = "missing_model"
    ocr_notes = {
        "timeout": "本地 OCR 环境探测超时，提取时将直接尝试运行识别程序。",
        "missing": "未发现可用本地OCR引擎；请检查 rapidocr-onnxruntime 环境或人工补充。",
        "error": "本地 OCR 解释器启动异常，请检查本机媒体环境后重试。",
    }
    return {
        "local_only": True,
        "ffmpeg": {
            "available": ffmpeg,
            "path": str(FFMPEG),
            "version": _first_line([str(FFMPEG), "-version"]) if ffmpeg else None,
        },
        "ffprobe": {
            "available": ffprobe,
            "path": str(FFPROBE),
            "version": _first_line([str(FFPROBE), "-version"]) if ffprobe else None,
        },
        "asr": {
            "available": whisper == "detected",
            "probe_status": whisper,
            "engine": "faster-whisper",
            "python": str(WHISPER_PYTHON),
            "default_model": model,
            "local_files_only": True,
        },
        "ocr": {
            "available": rapidocr == "detected",
            "probe_status": rapidocr,
            "engine": "rapidocr-onnxruntime" if rapidocr == "detected" else None,
            "python": str(MEDIA_VENV_PYTHON),
            "note": ocr_notes.get(rapidocr),
        },
        "supported_extensions": {
            "audio": sorted(AUDIO_EXTENSIONS),
            "video": sorted(VIDEO_EXTENSIONS),
            "image": sorted(IMAGE_EXTENSIONS),
        },
    }


def extract(source_path: Path, output_dir: Path) -> dict[str, Any]:
    source = Path(source_path).expanduser().resolve()
    if not source.exists() or not source.is_file():
        raise MediaExtractionError(f"媒体文件不存在：{source}")
    output = Path(output_dir).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)

    suffix = source.suffix.lower()
    if suffix in AUDIO_EXTENSIONS | VIDEO_EXTENSIONS:
        return _extract_asr(source, output, suffix in VIDEO_EXTENSIONS)
    if suffix in IMAGE_EXTENSIONS:
        return _extract_ocr(source, output)
    raise MediaExtractionError(f"不支持的媒体格式：{source.suffix or '无扩展名'}")


def _can_attempt(engine: dict[str, Any]) -> bool:
    # A slow environment probe must not veto the actual worker's longer deadline.
    return engine.get("available", False) or engine.get("probe_status") == "timeout"


def _extract_asr(source: Path, output: Path, is_video: bool) -> dict[str, Any]:
    caps = capabilities()
    if caps["asr"].get("probe_status") == "missing_media_tools":
        raise MediaExtractionError("请将 ffmpeg 和 ffprobe 加入 PATH，或设置 DISTILL_FFMPEG 和 DISTILL_FFPROBE。")
    if not _can_attempt(caps["asr"]) and not is_video:
        raise MediaExtractionError(_asr_unavailable(caps["asr"]))
    probe = _probe_media(source)
    (output / "ffprobe.json").write_text(json.dumps(probe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not _has_audio_stream(probe):
        if is_video:
            return _extract_silent_video_ocr(source, output, caps, probe)
        raise MediaExtractionError("未检测到音轨，无法进行ASR转写。")
    if not _can_attempt(caps["asr"]):
        raise MediaExtractionError(_asr_unavailable(caps["asr"]))

    requested_model = os.environ.get("DISTILL_WHISPER_MODEL") or DEFAULT_MODEL
    timeout = int(os.environ.get("DISTILL_MEDIA_TIMEOUT", DEFAULT_TIMEOUT_SECONDS))
    result_path = output / "asr_result.json"
    language = os.environ.get("DISTILL_WHISPER_LANGUAGE", "auto")
    initial_prompt = os.environ.get("DISTILL_WHISPER_INITIAL_PROMPT")
    model, warnings = _run_asr_with_fallback(source, output, result_path, requested_model, language, initial_prompt, timeout)
    payload = _read_json(result_path)
    text = _asr_evidence_text(payload.get("segments") or [])
    if not text.strip():
        raise MediaExtractionError("ASR完成但没有得到有效文字片段。")
    _write_environment(output, caps)
    result = {
        "text": text,
        "method": "asr_transcript",
        "artifacts": {
            "raw_json": str(result_path),
            "transcript_txt": str(output / "transcript.txt"),
            "srt": str(output / "transcript.srt"),
            "ffprobe": str(output / "ffprobe.json"),
            "environment": str(output / "environment.json"),
        },
        "engine": {
            "name": "faster-whisper",
            "model": model,
            "device": "cpu",
            "compute_type": "int8",
            "local_files_only": True,
            "version": payload.get("engine", {}).get("version"),
        },
        "media": {
            "kind": "video" if is_video else "audio",
            "audio_stream_present": True,
            "duration": probe.get("format", {}).get("duration"),
        },
    }
    if warnings:
        warning_path = output / "asr_warnings.json"
        warning_path.write_text(json.dumps(warnings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result["artifacts"]["warnings"] = str(warning_path)
        result["warnings"] = warnings
    if is_video:
        frame_ocr = _extract_video_frame_ocr(source, output, caps)
        ocr_text_path = Path(frame_ocr.get("artifacts", {}).get("text", ""))
        ocr_text = ocr_text_path.read_text(encoding="utf-8") if ocr_text_path.is_file() else ""
        if ocr_text.strip():
            result["text"] = result["text"] + "\n\n[video_frame_ocr_sampled]\n" + ocr_text.strip()
        result["video_frame_ocr"] = frame_ocr
        if frame_ocr.get("artifacts"):
            result["artifacts"]["video_frame_ocr_json"] = frame_ocr["artifacts"].get("json")
            result["artifacts"]["video_frame_ocr_text"] = frame_ocr["artifacts"].get("text")
    return result


def _extract_silent_video_ocr(source: Path, output: Path, caps: dict[str, Any], probe: dict[str, Any]) -> dict[str, Any]:
    frame_ocr = _extract_video_frame_ocr(source, output, caps)
    text_path = Path(frame_ocr.get("artifacts", {}).get("text", output / "video_frame_ocr.txt"))
    text = text_path.read_text(encoding="utf-8") if text_path.exists() else ""
    if not text.strip():
        reason = frame_ocr.get("reason") or ""
        raise MediaExtractionError("未检测到音轨，抽帧OCR也没有取得有效文字证据。" + reason)
    _write_environment(output, caps)
    return {
        "text": text,
        "method": "ocr",
        "artifacts": {
            "video_frame_ocr_json": frame_ocr["artifacts"].get("json"),
            "video_frame_ocr_text": frame_ocr["artifacts"].get("text"),
            "ffprobe": str(output / "ffprobe.json"),
            "environment": str(output / "environment.json"),
        },
        "engine": {
            "name": "rapidocr-onnxruntime",
            "scope": "sampled_video_frames",
        },
        "media": {
            "kind": "video",
            "audio_stream_present": False,
            "duration": probe.get("format", {}).get("duration"),
        },
        "video_frame_ocr": frame_ocr,
    }


def _asr_unavailable(engine: dict[str, Any]) -> str:
    if engine.get("probe_status") == "missing_model":
        return "本地模型缺失或不完整。请将 DISTILL_WHISPER_MODEL 指向完整的本地模型目录，或手工补录。"
    return "本地转写不可用。请检查 faster-whisper 安装与 DISTILL_WHISPER_PYTHON 解释器，或手工补录。"


def _run_asr_with_fallback(
    source: Path,
    output: Path,
    result_path: Path,
    requested_model: str,
    language: str,
    initial_prompt: str | None,
    timeout: int,
) -> tuple[str, list[dict[str, str]]]:
    models = [requested_model]
    if requested_model != DEFAULT_MODEL and "/" not in requested_model and model_present(DEFAULT_MODEL):
        models.append("small")
    warnings = []
    last_error = None
    for model in models:
        cmd = [
            str(WHISPER_PYTHON),
            str(PROJECT_ROOT / "scripts" / "media_worker.py"),
            "asr",
            str(source),
            "--output-dir",
            str(output),
            "--json-output",
            str(result_path),
            "--model",
            model,
            "--language",
            language,
        ]
        if initial_prompt:
            cmd.extend(["--initial-prompt", initial_prompt])
        try:
            _run_checked(cmd, timeout=timeout)
            return model, warnings
        except MediaExtractionError as exc:
            last_error = exc
            if model != models[-1]:
                warnings.append(
                    {
                        "type": "model_fallback",
                        "from": model,
                        "to": models[-1],
                        "reason": str(exc),
                    }
                )
                continue
            raise
    raise last_error or MediaExtractionError("ASR执行失败。")


def _extract_ocr(source: Path, output: Path) -> dict[str, Any]:
    caps = capabilities()
    if not _can_attempt(caps["ocr"]):
        raise MediaExtractionError(caps["ocr"]["note"])
    timeout = int(os.environ.get("DISTILL_MEDIA_TIMEOUT", DEFAULT_TIMEOUT_SECONDS))
    result_path = output / "ocr_result.json"
    cmd = [
        str(MEDIA_VENV_PYTHON),
        str(PROJECT_ROOT / "scripts" / "ocr_worker.py"),
        str(source),
        "--output-dir",
        str(output),
        "--json-output",
        str(result_path),
    ]
    _run_checked(cmd, timeout=timeout)
    payload = _read_json(result_path)
    text = "\n".join(item["text"].strip() for item in payload.get("items", []) if item.get("text", "").strip())
    if not text.strip():
        raise MediaExtractionError("OCR完成但没有识别到有效文字。")
    _write_environment(output, caps)
    return {
        "text": text,
        "method": "ocr",
        "artifacts": {
            "raw_json": str(result_path),
            "text": str(output / "ocr.txt"),
            "environment": str(output / "environment.json"),
        },
        "engine": {
            "name": "rapidocr-onnxruntime",
            "version": payload.get("engine", {}).get("version"),
        },
    }


def _probe_media(source: Path) -> dict[str, Any]:
    cmd = [
        str(FFPROBE),
        "-protocol_whitelist", "file",
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(source),
    ]
    completed = _run_checked(cmd, timeout=60)
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise MediaExtractionError("ffprobe输出不是有效JSON。") from exc


def _has_audio_stream(probe: dict[str, Any]) -> bool:
    return any(stream.get("codec_type") == "audio" for stream in probe.get("streams", []))


def _extract_video_frame_ocr(source: Path, output: Path, caps: dict[str, Any]) -> dict[str, Any]:
    result_path = output / "video_frame_ocr.json"
    text_path = output / "video_frame_ocr.txt"
    duration = _media_duration_seconds(output / "ffprobe.json")
    sample_times = _sample_times(duration)
    coverage = {
        "type": "sampled_video_frames",
        "note": "OCR只覆盖抽样帧，用于字幕/画面文字交叉复核，不能代表完整画面理解。",
        "sample_interval_seconds": sample_times[1] if len(sample_times) > 1 else None,
        "max_frames": max(1, int(os.environ.get("DISTILL_VIDEO_OCR_MAX_FRAMES", "12"))),
        "sample_times_seconds": sample_times,
        "duration_seconds": duration,
    }
    if not _can_attempt(caps.get("ocr", {})):
        coverage.update(frames_sampled=0, completed_times_seconds=[], failed_times_seconds=[])
        payload = {"available": False, "coverage": coverage, "reason": caps.get("ocr", {}).get("note")}
        result_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        text_path.write_text("", encoding="utf-8")
        return {"available": False, "coverage": coverage, "reason": payload["reason"],
                "artifacts": {"json": str(result_path), "text": str(text_path)}}

    frame_dir = output / "video_frames"
    frame_dir.mkdir(parents=True, exist_ok=True)
    items = []
    failures = []
    completed_times = []
    for index, time_seconds in enumerate(sample_times, start=1):
        frame = frame_dir / f"frame_{index:04d}_{round(time_seconds * 1000):06d}ms.png"
        try:
            _run_checked(
                [
                    str(FFMPEG),
                    "-protocol_whitelist", "file",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-ss",
                    str(time_seconds),
                    "-i",
                    str(source),
                    "-frames:v",
                    "1",
                    str(frame),
                ],
                timeout=60,
            )
            if not frame.is_file():
                raise MediaExtractionError("未能生成该时间点的视频帧。")
            frame_output = output / "video_frame_ocr" / frame.stem
            frame_output.mkdir(parents=True, exist_ok=True)
            frame_result = frame_output / "ocr_result.json"
            _run_checked(
                [
                    str(MEDIA_VENV_PYTHON),
                    str(PROJECT_ROOT / "scripts" / "ocr_worker.py"),
                    str(frame),
                    "--output-dir",
                    str(frame_output),
                    "--json-output",
                    str(frame_result),
                ],
                timeout=120,
            )
            frame_data = _read_json(frame_result)
            detections = frame_data.get("items") if isinstance(frame_data, dict) else None
            if not isinstance(detections, list) or any(
                not isinstance(item, dict) or not isinstance(item.get("text"), str) for item in detections
            ):
                raise MediaExtractionError("该帧 OCR 输出格式异常。")
            for item in detections:
                if item["text"].strip():
                    items.append({**item, "frame": frame.name, "time_seconds": time_seconds})
            completed_times.append(time_seconds)
        except (MediaExtractionError, OSError) as exc:
            failures.append({"time_seconds": time_seconds, "reason": str(exc)[:500]})
    coverage.update(frames_sampled=len(completed_times), completed_times_seconds=completed_times,
                    failed_times_seconds=[failure["time_seconds"] for failure in failures])
    payload = {"available": bool(completed_times), "coverage": coverage, "items": items, "failures": failures}
    lines = [f"[video_ocr {item['time_seconds']:.3f}s frame={item['frame']}] {item['text']}" for item in items]
    result_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    text_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return {
        "available": bool(payload.get("available")),
        "reason": failures[0]["reason"] if failures else None,
        "coverage": payload["coverage"],
        "artifacts": {"json": str(result_path), "text": str(text_path)},
        "item_count": len(payload.get("items", [])),
    }


def _media_duration_seconds(ffprobe_path: Path) -> float | None:
    try:
        probe = json.loads(ffprobe_path.read_text(encoding="utf-8"))
        value = probe.get("format", {}).get("duration")
        return float(value) if value is not None else None
    except Exception:
        return None


def _sample_times(duration: float | None) -> list[float]:
    max_frames = max(1, int(os.environ.get("DISTILL_VIDEO_OCR_MAX_FRAMES", "12")))
    # Spread a fixed frame budget over long recordings. End-of-stream has no frame.
    interval = max(10.0, (duration or 0) / max_frames)
    return [round(i * interval, 3) for i in range(max_frames)
            if duration is None or i * interval < duration] or [0.0]


def _asr_evidence_text(segments: list[dict[str, Any]]) -> str:
    lines = []
    for item in segments:
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        start = _timestamp(float(item.get("start", 0)))
        end = _timestamp(float(item.get("end", 0)))
        lines.append(f"[{start} --> {end}] {text}")
    return "\n".join(lines)


def _timestamp(seconds: float) -> str:
    total_ms = max(0, round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{milliseconds:03d}"


def _run_checked(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        completed = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaExtractionError(f"媒体提取超时：{cmd[0]}") from exc
    except OSError as exc:
        raise MediaExtractionError(f"无法启动本地媒体工具：{cmd[0]}") from exc
    if completed.returncode != 0:
        detail = _tail_error(completed.stderr or completed.stdout or "")
        raise MediaExtractionError(detail or f"命令执行失败：{cmd[0]}")
    return completed


def _tail_error(text: str, limit: int = 2000) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    value = "\n".join(lines[-20:])
    return value[-limit:]


def _read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise MediaExtractionError(f"提取器没有写出结果文件：{path}") from exc
    except json.JSONDecodeError as exc:
        raise MediaExtractionError(f"提取器结果不是有效JSON：{path}") from exc


def _write_environment(output: Path, caps: dict[str, Any]) -> None:
    (output / "environment.json").write_text(
        json.dumps({"capabilities": caps}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _module_status(python: Path, module: str) -> str:
    if not python.is_file():
        return "missing"
    # Locate the top-level package in its worker environment. Importing native model
    # runtimes here loads them twice and can exceed the short probe timeout.
    script = "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec(sys.argv[1]) else 3)"
    # This probe also runs inside a signed macOS bundle. Never write bytecode there.
    cmd = [str(python), "-I", "-B", "-c", script, module]
    try:
        result = subprocess.run(cmd, check=False, capture_output=True, timeout=10, shell=False)
    except subprocess.TimeoutExpired:
        return "timeout"
    except OSError:
        return "error"
    return {0: "detected", 3: "missing"}.get(result.returncode, "error")


def _first_line(cmd: list[str]) -> str | None:
    binary = shutil.which(cmd[0]) if not Path(cmd[0]).exists() else cmd[0]
    if not binary:
        return None
    try:
        completed = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=10, shell=False)
    except Exception:
        return None
    text = (completed.stdout or completed.stderr or "").strip()
    return text.splitlines()[0] if text else None
