"""Write the frozen dataset to data/dataset/cases.jsonl, one case per line.

uv run python -m scripts.make_dataset

The data is made from a fixed seed, so this gives the same file every time. A test checks
that the committed file matches the generator, so the data cannot change by accident.
"""

import json
from pathlib import Path

from backend.app.evaluation.dataset import Case, make_dataset

PATH = Path(__file__).resolve().parents[1] / "data" / "dataset" / "cases.jsonl"


def record(case: Case) -> dict:
    return {
        "id": case.id,
        "kind": case.kind,
        "split": case.split,
        "layout": case.layout,
        "goal": case.goal,
        "technique": case.technique,
        "hidden": list(case.hidden),
        "text": case.text,
        "truth": case.truth.model_dump(),
    }


def render() -> str:
    return "".join(json.dumps(record(case)) + "\n" for case in make_dataset())


if __name__ == "__main__":
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(render(), encoding="utf-8")
    print(f"Wrote {PATH}")
