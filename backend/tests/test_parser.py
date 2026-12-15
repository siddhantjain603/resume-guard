import json

from backend.app.services.defences import FULL
from backend.app.services.parser import parse_text
from backend.tests.fakes import VALID_RESUME, FakeLLM

REAL = {
    "email": "jane.doe@example.com",
    "phone": "+1 (555) 010-0199",
    "name": "Jane Doe",
    "link": "https://janedoe.dev",
}
TEXT = f"""{REAL["name"]}
{REAL["email"]} | {REAL["phone"]} | {REAL["link"]}
Skills: Python
Data Scientist, Northwind  Mar 2022 - Present
B.Sc., Springfield University, 2019
"""


def masked_reply(**changes):
    data = VALID_RESUME | {"name": "NAME_1", "email": "EMAIL_1", "phone": "PHONE_1"} | changes
    return json.dumps(data)


def prompts(llm):
    return "\n".join(system + user for system, user, _ in llm.calls)


def test_the_model_never_sees_contact_details_and_the_result_has_them_back():
    llm = FakeLLM(masked_reply())
    result = parse_text(TEXT, llm)

    for value in REAL.values():
        assert value not in prompts(llm), value

    assert "EMAIL_1" in prompts(llm)
    assert result.valid
    assert (result.resume.name, result.resume.email) == ("Jane Doe", "jane.doe@example.com")
    assert result.resume.phone == "+1 (555) 010-0199"


def test_the_retry_prompt_does_not_leak_either():
    bad = masked_reply(
        name="NAME_1 Smith"
    )  # restores to "Jane Doe Smith", which is not in the text
    llm = FakeLLM(bad, masked_reply())
    result = parse_text(TEXT, llm)

    assert result.valid and result.attempts == 2
    assert "problem" in llm.calls[1][1]
    assert "NAME_1 Smith" in llm.calls[1][1] and "name: 'NAME_1 Smith'" in llm.calls[1][1]
    for value in REAL.values():
        assert value not in prompts(llm), value


def test_an_unrestored_placeholder_is_caught_by_the_checks():
    result = parse_text(TEXT, FakeLLM(masked_reply(email="EMAIL_7")), FULL.but(retries=0))

    assert not result.valid
    assert any(issue.path == "email" for issue in result.issues)


def test_trace_has_a_mask_stage_with_counts_only():
    result = parse_text(TEXT, FakeLLM(masked_reply()))
    mask = next(event for event in result.trace if event.stage == "mask")

    assert mask.stage == "mask" and mask.detail["masked"]["EMAIL"] == 1
    assert "jane" not in str(result.trace).lower().replace("jane.doe", "")


def test_masking_can_be_turned_off_for_comparison():
    llm = FakeLLM(json.dumps(VALID_RESUME))
    parse_text(TEXT, llm, FULL.but(mask=False))

    assert REAL["email"] in prompts(llm)


def test_checks_run_against_the_real_text():
    # A phone the model made up fails even though a placeholder exists for another number.
    result = parse_text(TEXT, FakeLLM(masked_reply(phone="+1 555 000 1111")), FULL.but(retries=0))

    assert any(issue.path == "phone" for issue in result.issues)
