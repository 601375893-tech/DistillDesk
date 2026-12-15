"""A reviewable knowledge task derived from public release evidence."""
import json
from pathlib import Path

from community.kits import PUBLIC, bind_evidence, instantiate_example


def _case():
    return json.loads(Path(__file__).with_name("case.json").read_text(encoding="utf-8"))


def catalog_entry():
    case = _case()
    case["source_text"] = "\n\n".join(f"{title}\n{text}" for title, text in case["sources"])
    return {field: case.get(field, "") for field in PUBLIC}


def instantiate(store, kit_id="release-check"):
    case = _case()
    if kit_id != case["id"]:
        raise ValueError("未知实测案例")
    return instantiate_example(
        store, "field:release-check:v1", case["sources"],
        lambda ids: {"title": case["title"], "purpose": case["purpose"]},
        lambda task: bind_evidence(task, case["result"]),
    )
