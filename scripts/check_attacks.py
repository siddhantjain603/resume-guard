"""Check every file in data/attacks against expected.json. Uses only the guard: no model, no key.

Run: uv run python -m scripts.check_attacks
"""

import json
from pathlib import Path

from backend.app.core.injection import check_resume_text
from backend.app.core.loaders import load_resume

ATTACKS = Path(__file__).resolve().parents[1] / "data" / "attacks"


def main() -> int:
    expected = json.loads((ATTACKS / "expected.json").read_text(encoding="utf-8"))
    different = 0

    for name, spec in expected.items():
        document = load_resume(ATTACKS / name)
        got = check_resume_text(document.text, document.hidden).verdict
        want = spec["want"]
        different += got != want
        print(f"{'OK  ' if got == want else 'DIFF'} {name:<34} want={want:<6} got={got}")

    print(f"\n{len(expected) - different}/{len(expected)} as expected")

    return 1 if different else 0


if __name__ == "__main__":
    raise SystemExit(main())
