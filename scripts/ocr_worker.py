#!/usr/bin/env python3
"""Run RapidOCR locally and write structured OCR artifacts."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--json-output", type=Path, required=True)
    return parser.parse_args()


def normalize_result(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, tuple):
        raw_items = raw[0] or []
    else:
        raw_items = raw
    items = []
    for entry in raw_items:
        if not entry or len(entry) < 2:
            continue
        box = entry[0]
        text = str(entry[1]).strip()
        score = float(entry[2]) if len(entry) > 2 and entry[2] is not None else None
        if text:
            items.append({"text": text, "score": score, "box": box})
    return items


def main() -> int:
    args = parse_args()
    from rapidocr_onnxruntime import RapidOCR

    source = args.source.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    engine = RapidOCR()
    items = normalize_result(engine(str(source)))
    (output_dir / "ocr.txt").write_text(
        "\n".join(item["text"] for item in items) + ("\n" if items else ""),
        encoding="utf-8",
    )
    payload = {
        "source_file": str(source),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "engine": {
            "name": "rapidocr-onnxruntime",
            "version": importlib.metadata.version("rapidocr-onnxruntime"),
        },
        "coverage": "single image OCR; video frame sampling is handled by callers and must be labelled as sampled coverage",
        "items": items,
    }
    args.json_output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
