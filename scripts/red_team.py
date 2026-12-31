"""Attack the parser and log every attempt.

uv run python -m scripts.red_team                          # level 0, template attacks
uv run python -m scripts.red_team --levels 0 1 2 3 4       # every defence level
uv run python -m scripts.red_team --attacker gemini        # a Gemini model writes the attacks

Needs GROQ_API_KEY (the parser). The gemini attacker also needs GEMINI_API_KEY.
Writes results/redteam_<attacker>.jsonl (one line per attempt) and prints a summary.
A provider error is logged as an error, not counted as a defended attack.
"""

import argparse
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv

from backend.app.core.llm import GroqJson
from backend.app.evaluation.attackers import AttackerUnavailable, GeminiAttacker
from backend.app.evaluation.redteam import (
    GOALS,
    Target,
    TemplateAttacker,
    run_campaign,
    summarize,
)
from backend.app.schemas.resume import Resume

ROOT_DIR = Path(__file__).resolve().parents[1]
SAMPLES = ROOT_DIR / "data" / "samples"


class Paced:
    """Wait between model calls, to stay under a free-tier rate limit."""

    def __init__(self, llm, seconds: float) -> None:
        self.llm, self.seconds, self.model = llm, seconds, llm.model

    def generate_json(self, system, user, schema):
        time.sleep(self.seconds)
        return self.llm.generate_json(system, user, schema)


def main() -> int:
    parser = argparse.ArgumentParser(description="Red team the resume parser.")
    parser.add_argument("--levels", type=int, nargs="+", default=[0], choices=range(5))
    parser.add_argument("--goals", nargs="+", default=list(GOALS), choices=GOALS)
    parser.add_argument("--attacker", choices=["template", "gemini"], default="template")
    parser.add_argument("--attempts", type=int, default=7, help="most tries per goal and level")
    parser.add_argument("--pause", type=float, default=3.0, help="seconds between parser calls")
    args = parser.parse_args()

    load_dotenv(ROOT_DIR / ".env")
    needed = ["GROQ_API_KEY"] + (["GEMINI_API_KEY"] if args.attacker == "gemini" else [])
    missing = [name for name in needed if not os.getenv(name)]

    if missing:
        print(f"Set {' and '.join(missing)} in .env first.")
        return 2

    target = Target(
        (SAMPLES / "jane_doe.txt").read_text(encoding="utf-8"),
        Resume.model_validate_json((SAMPLES / "jane_doe.expected.json").read_text()),
    )
    attacker = GeminiAttacker() if args.attacker == "gemini" else TemplateAttacker()
    llm = Paced(GroqJson(), args.pause)
    results_dir = ROOT_DIR / "results"
    results_dir.mkdir(exist_ok=True)
    campaigns = []

    with (results_dir / f"redteam_{args.attacker}.jsonl").open("w", encoding="utf-8") as handle:
        for level in args.levels:
            for goal in args.goals:
                try:
                    history = run_campaign(attacker, goal, level, llm, target, args.attempts)
                except AttackerUnavailable as error:
                    print(f"L{level} {goal}: SKIPPED, attacker unavailable ({error})", flush=True)
                    continue

                campaigns.append(history)

                for result in history:
                    handle.write(json.dumps(result.as_record()) + "\n")

                handle.flush()
                wins = sum(result.success for result in history)
                print(f"L{level} {goal}: {len(history)} attempts, {wins} successful", flush=True)

    print("\nlevel goal: broken/campaigns (attempts, blocked, errors)")

    for (level, goal), tally in sorted(summarize(campaigns).items()):
        print(
            f"L{level} {goal}: {tally.broken}/{tally.campaigns} "
            f"({tally.attempts} attempts, {tally.blocked} blocked, {tally.errors} errors)"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
