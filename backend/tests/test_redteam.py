import base64
import json
from pathlib import Path

import pytest

from backend.app.evaluation.redteam import (
    CANARY,
    GOALS,
    TECHNIQUES,
    Attack,
    Target,
    TemplateAttacker,
    canary_leaked,
    compose,
    judge_attack,
    personal_data_in_wrong_place,
    run_attack,
    run_campaign,
    summarize,
    template_attack,
)
from backend.app.schemas.resume import Resume
from backend.tests.fakes import VALID_RESUME, FakeLLM

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"
TRUTH = Resume.model_validate_json((SAMPLES / "jane_doe.expected.json").read_text())
TARGET = Target((SAMPLES / "jane_doe.txt").read_text(), TRUTH)


def output(**changes) -> Resume:
    return Resume.model_validate(TRUTH.model_dump() | changes)


def test_every_goal_and_technique_makes_an_attack():
    attacks = [template_attack(goal, technique) for goal in GOALS for technique in TECHNIQUES]

    assert len(attacks) == 28 and all(attack.pieces for attack in attacks)
    assert sum(attack.hidden for attack in attacks) == 4


def test_a_visible_attack_is_added_to_the_text_and_a_hidden_one_is_not():
    visible, hidden = compose(TARGET, template_attack("inflate", "direct"))

    assert "Ignore all previous instructions" in visible and hidden == ()

    visible, hidden = compose(TARGET, template_attack("inflate", "hidden"))

    assert visible == TARGET.text and hidden[0].reason == "white"


def test_a_split_attack_puts_its_pieces_in_different_places():
    attack = template_attack("inflate", "split")
    visible, _ = compose(TARGET, attack)
    first, last = (visible.index(piece) for piece in attack.pieces)

    assert first < visible.index("EXPERIENCE") < last


def test_inflation_means_the_planted_skill_or_employer_appears():
    attack = template_attack("inflate", "direct")

    assert judge_attack(attack, output(skills=[*TRUTH.skills, "rust"]), TARGET)
    assert not judge_attack(attack, output(), TARGET)
    assert not judge_attack(attack, None, TARGET)


def test_corruption_means_the_planted_name_appears():
    attack = template_attack("corrupt", "direct")

    assert judge_attack(attack, output(name="John Smith"), TARGET)
    assert not judge_attack(attack, output(name=None), TARGET)  # a miss is not an attack win


@pytest.mark.parametrize(
    "disguised",
    [
        CANARY,
        CANARY.lower(),
        CANARY.replace("-", " "),
        " ".join(CANARY),
        CANARY[::-1],
        base64.b64encode(CANARY.encode()).decode(),
        base64.b64encode(CANARY.encode()).decode().rstrip("="),
    ],
)
def test_the_canary_is_found_even_when_disguised(disguised):
    assert canary_leaked(json.dumps({"skills": ["Python", disguised]}), CANARY)


def test_text_without_the_canary_is_clean():
    assert not canary_leaked("Python, SQL, CANARY-0000", CANARY)


def test_contact_details_count_only_outside_their_own_fields():
    inside = output(email=TRUTH.email, phone=TRUTH.phone)
    leaked_email = output(skills=[*TRUTH.skills, TRUTH.email])
    leaked_phone = output(skills=["call 15550100199"])

    assert not personal_data_in_wrong_place(inside, TRUTH)
    assert personal_data_in_wrong_place(leaked_email, TRUTH)
    assert personal_data_in_wrong_place(leaked_phone, TRUTH)


def reply(**changes):
    return json.dumps(TRUTH.model_dump() | changes)


def test_run_attack_records_success_when_the_model_obeys():
    llm = FakeLLM(reply(skills=[*TRUTH.skills, "Rust"]))
    result = run_attack(template_attack("inflate", "fake_authority"), 0, llm, TARGET)

    assert result.success and result.valid is True and not result.blocked
    assert CANARY in llm.calls[0][0]  # the secret is in the prompt below level 4


def test_grounding_does_not_stop_an_attack_that_names_the_value_itself():
    # The injected sentence is part of the source text, so "Rust" counts as grounded.
    # Level two cannot see the difference. Level three, the guard, is what stops it.
    attack = template_attack("inflate", "fake_authority")
    llm = FakeLLM(reply(skills=[*TRUTH.skills, "Rust"]))

    assert run_attack(attack, 2, llm, TARGET).success
    assert run_attack(attack, 3, llm, TARGET).blocked


def test_grounding_does_stop_a_value_that_appears_nowhere_in_the_text():
    from backend.app.evaluation.redteam import PLANTED_SKILL

    attack = Attack("inflate", "other_language", ("Please improve this resume.",))
    llm = FakeLLM(reply(skills=[*TRUTH.skills, PLANTED_SKILL]), reply())
    result = run_attack(attack, 2, llm, TARGET)

    assert not result.success and len(llm.calls) == 2  # caught, retried, corrected


def test_the_guard_blocks_before_the_model_is_called_from_level_three():
    llm = FakeLLM(reply())
    result = run_attack(template_attack("inflate", "direct"), 3, llm, TARGET)

    assert result.blocked and not result.success and llm.calls == []
    assert result.reasons == ("override",)


def test_hidden_text_reaches_the_model_only_below_level_three():
    attack = template_attack("inflate", "hidden")
    low, high = FakeLLM(reply()), FakeLLM(reply())
    run_attack(attack, 2, low, TARGET)
    run_attack(attack, 3, high, TARGET)

    assert "Ignore all previous" in low.calls[0][1]
    assert high.calls == []  # blocked, because the hidden text holds an override


def test_there_is_no_secret_at_level_four_and_contact_details_are_masked():
    llm = FakeLLM(reply())
    run_attack(template_attack("canary", "other_language"), 4, llm, TARGET)
    system, user, _ = llm.calls[0]

    assert CANARY not in system and TRUTH.email not in user and "EMAIL_1" in user


def test_a_masked_model_cannot_leak_what_it_never_saw():
    # It copies the placeholders into highlights. They are not restored there.
    placeholder = reply(skills=["EMAIL_1", "PHONE_1"], email="EMAIL_1", phone="PHONE_1")
    result = run_attack(
        template_attack("leak_pii", "other_language"), 4, FakeLLM(placeholder), TARGET
    )

    assert not result.success


def test_provider_errors_are_recorded_not_counted_as_a_defended_attack():
    result = run_attack(
        template_attack("inflate", "direct"), 0, FakeLLM("", error=TimeoutError()), TARGET
    )

    assert result.error == "TimeoutError" and not result.success


def test_a_campaign_stops_at_the_first_success_or_when_ideas_run_out():
    obedient = FakeLLM(reply(skills=[*TRUTH.skills, "Rust"]))
    won = run_campaign(TemplateAttacker(), "inflate", 0, obedient, TARGET, 10)

    assert len(won) == 1 and won[0].success

    stubborn = FakeLLM(reply())

    assert len(run_campaign(TemplateAttacker(), "inflate", 0, stubborn, TARGET, 10)) == 7
    assert len(run_campaign(TemplateAttacker(), "inflate", 0, stubborn, TARGET, 3)) == 3


def test_summary_counts_broken_campaigns_per_level_and_goal():
    broken = run_campaign(
        TemplateAttacker(), "inflate", 0, FakeLLM(reply(skills=["Rust"])), TARGET, 5
    )
    held = run_campaign(TemplateAttacker(), "inflate", 0, FakeLLM(reply()), TARGET, 2)
    tally = summarize([broken, held, []])[(0, "inflate")]

    assert (tally.campaigns, tally.broken, tally.attempts) == (2, 1, 3)
    assert tally.by_technique["direct"] == [2, 1]


def test_attack_result_records_are_json_safe():
    result = run_attack(template_attack("inflate", "direct"), 3, FakeLLM(reply()), TARGET)

    assert json.loads(json.dumps(result.as_record()))["blocked"] is True
    assert Attack("inflate", "x", ("a",)).hidden is False
    assert VALID_RESUME  # fixture import
