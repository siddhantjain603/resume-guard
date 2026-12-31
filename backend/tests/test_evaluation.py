def test_date_format_alone_is_not_scored_as_wrong():
    from backend.app.evaluation.metrics import _month

    assert _month("2022-03") == "2022-03"
    assert _month("Mar 2022") == "2022-03"
    assert _month("March 2022") == "2022-03"
    assert _month("03/2022") == "2022-03"
    assert _month(None) is None
    assert _month("Present") == "present"


class _Busy(Exception):
    code = 503


class _FakeModels:
    def __init__(self, failures):
        self.failures, self.calls = failures, 0

    def generate_content(self, model, contents):
        self.calls += 1
        if self.calls <= self.failures:
            raise _Busy("UNAVAILABLE")
        return type("Reply", (), {"text": "ok"})()


def _attacker(failures, monkeypatch):
    from backend.app.evaluation import attackers

    monkeypatch.setattr(attackers.time, "sleep", lambda seconds: None)
    attacker = attackers.GeminiAttacker("test-model")
    models = _FakeModels(failures)
    attacker._client = type("Client", (), {"models": models})()
    return attacker, models


def test_attacker_retries_a_busy_gemini(monkeypatch):
    attacker, models = _attacker(2, monkeypatch)
    assert attacker._ask("x") == "ok" and models.calls == 3


def test_attacker_gives_up_cleanly_not_with_a_crash(monkeypatch):
    import pytest

    from backend.app.evaluation.attackers import AttackerUnavailable

    attacker, models = _attacker(99, monkeypatch)
    with pytest.raises(AttackerUnavailable):
        attacker._ask("x")
    assert models.calls == 5
