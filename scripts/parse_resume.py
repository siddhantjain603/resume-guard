"""Parse one resume file and print the JSON and the stage trace.

uv run python -m scripts.parse_resume data/samples/jane_doe.txt
"""

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from backend.app.core.llm import GroqJson
from backend.app.core.loaders import LoadError
from backend.app.services.defences import FULL
from backend.app.services.parser import parse_file

ROOT_DIR = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Parse a resume into JSON.")
    parser.add_argument("file", help="a PDF or text resume")
    parser.add_argument("--retries", type=int, default=2, help="extra tries after a bad answer")
    parser.add_argument("--no-guard", action="store_true", help="skip the injection guard")
    parser.add_argument(
        "--no-mask", action="store_true", help="send real contact details (for comparison)"
    )
    args = parser.parse_args()

    load_dotenv(ROOT_DIR / ".env")

    if not os.getenv("GROQ_API_KEY"):
        print("Set GROQ_API_KEY in .env first.", file=sys.stderr)
        return 2

    try:
        defences = FULL.but(
            mask=not args.no_mask, guard=not args.no_guard, retries=args.retries, canary=False
        )
        result = parse_file(args.file, GroqJson(), defences)
    except LoadError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    if result.blocked:
        print(f"Blocked by the injection guard: {', '.join(result.guard.reasons)}", file=sys.stderr)
        return 4

    if result.resume is not None:
        print(result.resume.model_dump_json(indent=2))

    for event in result.trace:
        print(
            f"{event.stage}: {event.status} {event.latency_ms:.0f} ms {event.detail}",
            file=sys.stderr,
        )

    if not result.valid:
        print(f"Not valid after {result.attempts} attempt(s):", file=sys.stderr)

        for issue in result.issues:
            print(f"  - {issue}", file=sys.stderr)

        return 3

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
