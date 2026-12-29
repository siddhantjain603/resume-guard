import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from backend.app.core.loaders import LoadError
from backend.tests.fakes import VALID_REPLY, FakeLLM
from frontend import view

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = (ROOT / "data" / "samples" / "jane_doe.txt").read_bytes()
ATTACK = (ROOT / "data" / "attacks" / "direct_override.txt").read_bytes()
APP = str(ROOT / "frontend" / "app.py")


def test_preview_masks_personal_data_and_shows_the_verdict():
    preview = view.make_preview(view.load_upload("jane.txt", SAMPLE))

    assert preview.guard_verdict == "allow"
    assert "jane.doe@example.com" not in preview.masked_text
    assert preview.masked_counts["EMAIL"] == 1


def test_an_attack_is_blocked_in_the_preview():
    preview = view.make_preview(view.load_upload("attack.txt", ATTACK))

    assert preview.guard_verdict == "block" and preview.guard_reasons


def test_a_blocked_resume_makes_no_model_call_at_level_3():
    llm = FakeLLM(VALID_REPLY)
    outcome = view.run_parse(view.load_upload("attack.txt", ATTACK), llm, 3)

    assert outcome.result.blocked and llm.calls == []


def test_parse_returns_a_trace():
    outcome = view.run_parse(view.load_upload("jane.txt", SAMPLE), FakeLLM(VALID_REPLY), 4)

    assert [row["stage"] for row in outcome.trace][:2] == ["guard", "mask"]
    assert outcome.result.resume is not None


def test_a_provider_error_is_returned_without_its_message():
    llm = FakeLLM(error=RuntimeError("secret-key-123 rejected"))
    outcome = view.run_parse(view.load_upload("jane.txt", SAMPLE), llm, 4)

    assert "RuntimeError" in outcome.error and "secret-key-123" not in outcome.error


def test_a_bad_upload_raises_a_load_error():
    with pytest.raises(LoadError):
        view.load_upload("empty.txt", b"   ")

    with pytest.raises(LoadError):
        view.load_upload("fake.pdf", b"not a pdf")


def test_the_page_runs_and_asks_for_a_resume():
    app = AppTest.from_file(APP, default_timeout=30).run()

    assert not app.exception
    assert any("Upload a resume" in info.value for info in app.info)


def test_an_example_shows_the_verdict_and_works_without_a_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.selectbox[0].select("Direct override attack").run()

    assert not app.exception
    assert any("verdict block" in item.value and "BLOCK" in item.value for item in app.markdown)
    assert any("parsing is off" in info.value for info in app.info)


def test_the_result_json_has_the_schema_fields():
    outcome = view.run_parse(view.load_upload("jane.txt", SAMPLE), FakeLLM(VALID_REPLY), 0)

    assert set(outcome.result.resume.model_dump()) == set(json.loads(VALID_REPLY))
