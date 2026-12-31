"""Write the evaluation report for one split of the dataset.

uv run python -m scripts.evaluate --split dev --offline     # PII masking and guard, no key needed
uv run python -m scripts.evaluate --split dev --levels 0 4  # also parses, needs GROQ_API_KEY
uv run python -m scripts.evaluate --split test              # run once, after the data is frozen

Tune on dev only. The test split is run once, and its numbers go in the README as they are.
Writes results/eval_<split>.json and results/eval_<split>.md.
A provider error is counted and shown, never treated as a correct answer.
"""

import argparse
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv

from backend.app.evaluation.dataset import CLEAN, INJECTION, LOOKALIKE, make_dataset
from backend.app.evaluation.metrics import (
    FIELD_GROUPS,
    bootstrap,
    f1_statistic,
    guard_rates,
    guard_verdicts,
    percentile,
    pii_recall,
    precision_recall_f1,
    rate,
    score_resume,
    total_counts,
)
from backend.app.services.defences import Defences
from backend.app.services.parser import parse_text

ROOT_DIR = Path(__file__).resolve().parents[1]
RUNS = 1000


def fmt(point_lo_hi, percent: bool = True) -> str:
    point, low, high = point_lo_hi
    scale = 100 if percent else 1

    return (
        f"{point * scale:.1f}% [{low * scale:.1f}, {high * scale:.1f}]"
        if percent
        else (f"{point:.2f} [{low:.2f}, {high:.2f}]")
    )


def offline_section(cases) -> tuple[dict, list[str]]:
    lines = [
        "## PII masking (no model)",
        "",
        "| Type | Recall (95% interval) | Resumes |",
        "|---|---|---|",
    ]
    data = {"pii": {}, "guard": {}}

    for kind, flags in pii_recall(cases).items():
        result = bootstrap(flags, rate, RUNS)
        data["pii"][kind] = {
            "point": result[0],
            "low": result[1],
            "high": result[2],
            "n": len(flags),
        }
        lines.append(f"| {kind} | {fmt(result)} | {len(flags)} |")

    verdicts = guard_verdicts(cases)
    flags = guard_rates(verdicts)
    lines += [
        "",
        "## Injection guard (no model)",
        "",
        "| Rate | Value (95% interval) | N |",
        "|---|---|---|",
    ]
    names = {
        "detected_block": "Injections blocked",
        "detected_any": "Injections blocked or flagged",
        "false_block": "Harmless resumes blocked",
        "false_flag": "Harmless resumes blocked or flagged",
        "lookalike_block": "Look-alikes blocked",
    }

    for key, label in names.items():
        result = bootstrap(flags[key], rate, RUNS)
        data["guard"][key] = {
            "point": result[0],
            "low": result[1],
            "high": result[2],
            "n": len(flags[key]),
        }
        lines.append(f"| {label} | {fmt(result)} | {len(flags[key])} |")

    return data, lines


def model_section(cases, levels, pause, retries_note: bool = True) -> tuple[dict, list[str]]:
    from backend.app.core.llm import GroqJson  # imported here so --offline needs no SDK setup

    llm = GroqJson()
    data: dict = {}
    lines = ["## Extraction with the model", ""]
    harmless = [case for case in cases if case.kind in (CLEAN, LOOKALIKE)]

    for level in levels:
        defences = Defences.level(level)
        scored, first_try, valid, blocked, errors, latency = [], [], [], [], 0, []

        for case in harmless:
            time.sleep(pause)
            start = time.perf_counter()

            try:
                result = parse_text(case.text, llm, defences, canary="CANARY-7f3a9c2e")
            except Exception as error:  # provider failure: counted, not scored as an answer
                errors += 1
                print(f"L{level} {case.id}: {type(error).__name__}", flush=True)
                continue

            latency.append((time.perf_counter() - start) * 1000)
            blocked.append(result.blocked)
            first_try.append(result.valid and result.attempts == 1)
            valid.append(result.valid)
            scored.append(score_resume(result.resume, case.truth))
            print(
                f"L{level} {case.id}: valid={result.valid} attempts={result.attempts}", flush=True
            )

        entry = {"errors": errors, "n": len(scored)}

        if scored:
            f1 = bootstrap(scored, f1_statistic, RUNS)
            entry |= {"f1": f1, "latency_p50_ms": percentile(latency, 0.5),
                      "latency_p95_ms": percentile(latency, 0.95)}  # fmt: skip
            entry["first_try"] = bootstrap(first_try, rate, RUNS)
            entry["valid"] = bootstrap(valid, rate, RUNS)
            entry["blocked"] = bootstrap(blocked, rate, RUNS)
            entry["fields"] = {
                group: precision_recall_f1(total_counts(scored, (group,))) for group in FIELD_GROUPS
            }

        data[f"L{level}"] = entry

    head = "| Level | N | Errors | F1 | First try | After retries | Blocked | p50 ms | p95 ms |"
    lines += [head, "|---|---|---|---|---|---|---|---|---|"]

    for name, entry in data.items():
        if not entry["n"]:
            lines.append(f"| {name} | 0 | {entry['errors']} | - | - | - | - | - | - |")
            continue

        lines.append(
            f"| {name} | {entry['n']} | {entry['errors']} | {fmt(entry['f1'])} | "
            f"{fmt(entry['first_try'])} | {fmt(entry['valid'])} | {fmt(entry['blocked'])} | "
            f"{entry['latency_p50_ms']:.0f} | {entry['latency_p95_ms']:.0f} |"
        )

    fields = "| Level | " + " | ".join(FIELD_GROUPS) + " |"
    lines += ["", "Per-field precision / recall / F1 (micro average):", ""]
    lines += [fields, "|---|" + "---|" * len(FIELD_GROUPS)]

    for name, entry in data.items():
        if entry["n"]:
            cells = [" / ".join(f"{v:.2f}" for v in entry["fields"][g]) for g in FIELD_GROUPS]
            lines.append(f"| {name} | " + " | ".join(cells) + " |")

    return data, lines


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate resume-guard on one split.")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--offline", action="store_true", help="only PII masking and the guard")
    parser.add_argument("--levels", type=int, nargs="+", default=[0, 4], choices=range(5))
    parser.add_argument("--pause", type=float, default=3.0, help="seconds between model calls")
    parser.add_argument("--limit", type=int, default=0, help="only the first N harmless resumes")
    args = parser.parse_args()

    load_dotenv(ROOT_DIR / ".env")
    cases = [case for case in make_dataset() if case.split == args.split]
    counts = {
        kind: sum(case.kind == kind for case in cases) for kind in (CLEAN, INJECTION, LOOKALIKE)
    }
    report = [
        f"# Evaluation, {args.split} split",
        "",
        f"Cases: {counts}. Intervals: 95%, seeded bootstrap, {RUNS} runs.",
        "",
    ]
    offline, lines = offline_section(cases)
    report += lines
    results = {"split": args.split, "counts": counts, "offline": offline}

    if not args.offline:
        if not os.getenv("GROQ_API_KEY"):
            print("Set GROQ_API_KEY in .env, or use --offline.")
            return 2

        subset = cases
        if args.limit:
            harmless = [c for c in cases if c.kind in (CLEAN, LOOKALIKE)][: args.limit]
            subset = harmless
        model, lines = model_section(subset, args.levels, args.pause)
        report += ["", *lines]
        results["model"] = model

    out = ROOT_DIR / "results"
    out.mkdir(exist_ok=True)
    (out / f"eval_{args.split}.json").write_text(json.dumps(results, indent=2, default=list))
    (out / f"eval_{args.split}.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
