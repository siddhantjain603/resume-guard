"""Parse one resume file and print the JSON and the stage trace.

uv run python -m scripts.parse_resume data/samples/jane_doe.txt
"""

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from backend.app.core.extract import ExtractionError, extract_resume
from backend.app.core.llm import GroqJson
from backend.app.core.loaders import LoadError, load_resume

ROOT_DIR = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Parse a resume into JSON.")
    parser.add_argument("file", help="a PDF or text resume")
    args = parser.parse_args()

    load_dotenv(ROOT_DIR / ".env")

    if not os.getenv("GROQ_API_KEY"):
        print("Set GROQ_API_KEY in .env first.", file=sys.stderr)
        return 2

    try:
        document = load_resume(args.file)
        result = extract_resume(document.text, GroqJson())
    except (LoadError, ExtractionError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(result.resume.model_dump_json(indent=2))

    for event in result.trace:
        print(
            f"{event.stage}: {event.status} {event.latency_ms:.0f} ms {event.detail}",
            file=sys.stderr,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
