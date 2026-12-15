import sys
import types

import pytest

from backend.app.core.llm import GroqJson


class BadRequestError(Exception):
    pass


def install_fake_groq(monkeypatch, responses):
    """Replace the groq module. `responses` are returned in order, or raised if exceptions."""
    calls = []

    class Completions:
        def create(self, **kwargs):
            calls.append(kwargs)
            item = responses.pop(0)

            if isinstance(item, Exception):
                raise item

            message = types.SimpleNamespace(content=item)
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message)])

    class Groq:
        def __init__(self, **kwargs):
            self.chat = types.SimpleNamespace(completions=Completions())

    module = types.SimpleNamespace(Groq=Groq, BadRequestError=BadRequestError)
    monkeypatch.setitem(sys.modules, "groq", module)

    return calls


def test_strict_schema_mode_is_tried_first(monkeypatch):
    calls = install_fake_groq(monkeypatch, ['{"a": 1}'])
    reply, mode = GroqJson("openai/gpt-oss-120b").generate_json("sys", "user", {"type": "object"})

    assert (reply, mode) == ('{"a": 1}', "json_schema")
    assert calls[0]["response_format"]["json_schema"]["strict"] is True
    assert calls[0]["reasoning_effort"] == "low"


def test_refused_schema_falls_back_to_json_object_mode(monkeypatch):
    calls = install_fake_groq(monkeypatch, [BadRequestError("schema"), '{"a": 1}'])
    reply, mode = GroqJson("other-model").generate_json("sys", "user", {"type": "object"})

    assert mode == "json_object"
    assert calls[1]["response_format"] == {"type": "json_object"}
    assert "JSON schema" in calls[1]["messages"][0]["content"]
    assert "reasoning_effort" not in calls[1]


def test_other_errors_are_not_retried(monkeypatch):
    install_fake_groq(monkeypatch, [TimeoutError()])

    with pytest.raises(TimeoutError):
        GroqJson("m").generate_json("s", "u", {})
