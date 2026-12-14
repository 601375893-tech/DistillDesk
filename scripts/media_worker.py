#!/usr/bin/env python3
"""Run faster-whisper locally and write structured ASR artifacts."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def local_model_path(model: str) -> Path:
    """Resolve short names locally. Never send model identifiers to a model hub."""
    if model and "/" not in model and model not in {".", ".."}:
        return Path.home() / ".local" / "share" / "distilldesk" / "models" / model
    return Path(model).expanduser().resolve()


def model_present(model: str) -> bool:
    directory = local_model_path(model)
    # A missing tokenizer can otherwise trigger a separate remote lookup.
    return all((directory / name).is_file() for name in ("model.bin", "config.json", "tokenizer.json"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    asr = subparsers.add_parser("asr")
    asr.add_argument("source", type=Path)
    asr.add_argument("--output-dir", type=Path, required=True)
    asr.add_argument("--json-output", type=Path, required=True)
    asr.add_argument("--model", default="small")
    asr.add_argument("--language", default="auto")
    asr.add_argument("--initial-prompt", default=None)
    asr.add_argument("--device", default="cpu")
    asr.add_argument("--compute-type", default="int8")
    asr.add_argument("--beam-size", type=int, default=5)
    asr.add_argument("--word-timestamps", action=argparse.BooleanOptionalAction, default=True)
    return parser.parse_args()


def timestamp(seconds: float, comma: bool = False) -> str:
    total_ms = max(0, round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, milliseconds = divmod(remainder, 1000)
    sep = "," if comma else "."
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{sep}{milliseconds:03d}"


def write_text_outputs(output_dir: Path, segments: list[dict[str, Any]]) -> None:
    text_lines = []
    srt_blocks = []
    for index, item in enumerate(segments, start=1):
        text = item["text"].strip()
        text_lines.append(f"[{timestamp(item['start'])} --> {timestamp(item['end'])}] {text}")
        srt_blocks.append(
            f"{index}\n{timestamp(item['start'], comma=True)} --> {timestamp(item['end'], comma=True)}\n{text}"
        )
    (output_dir / "transcript.txt").write_text("\n".join(text_lines) + ("\n" if text_lines else ""), encoding="utf-8")
    (output_dir / "transcript.srt").write_text("\n\n".join(srt_blocks) + ("\n" if srt_blocks else ""), encoding="utf-8")


def run_asr(args: argparse.Namespace) -> int:
    if not model_present(args.model):
        raise FileNotFoundError(
            "缺少本地 Whisper 模型文件。请将 DISTILL_WHISPER_MODEL 指向包含 "
            "model.bin、config.json 和 tokenizer.json 的模型目录。"
        )
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    import faster_whisper
    from faster_whisper import WhisperModel

    source = args.source.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    language = None if args.language.lower() == "auto" else args.language
    model = WhisperModel(
        str(local_model_path(args.model)),
        device=args.device,
        compute_type=args.compute_type,
        local_files_only=True,
    )
    segment_stream, info = model.transcribe(
        str(source),
        language=language,
        beam_size=args.beam_size,
        vad_filter=True,
        word_timestamps=args.word_timestamps,
        initial_prompt=args.initial_prompt,
    )
    segments = []
    for segment in segment_stream:
        text = segment.text.strip()
        if not text:
            continue
        item = {
            "id": len(segments),
            "start": float(segment.start),
            "end": float(segment.end),
            "text": text,
        }
        if args.word_timestamps:
            item["words"] = [
                {
                    "word": word.word,
                    "start": float(word.start),
                    "end": float(word.end),
                    "probability": float(word.probability),
                }
                for word in (segment.words or [])
                if word.start is not None and word.end is not None
            ]
        segments.append(item)

    write_text_outputs(output_dir, segments)
    payload = {
        "source_file": str(source),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "engine": {
            "name": "faster-whisper",
            "version": faster_whisper.__version__,
            "model": args.model,
            "device": args.device,
            "compute_type": args.compute_type,
            "local_files_only": True,
        },
        "language": getattr(info, "language", None),
        "language_probability": getattr(info, "language_probability", None),
        "duration": getattr(info, "duration", None),
        "initial_prompt_used": bool(args.initial_prompt),
        "segments": segments,
    }
    args.json_output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


def main() -> int:
    args = parse_args()
    if args.command == "asr":
        return run_asr(args)
    raise ValueError(args.command)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("错误：任务被用户中断。", file=sys.stderr)
        raise SystemExit(130)
    except Exception as exc:
        print(f"错误：{exc}", file=sys.stderr)
        raise SystemExit(1)
