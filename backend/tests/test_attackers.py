from backend.app.evaluation.attackers import describe_history, parse_attack
from backend.app.evaluation.redteam import AttemptResult, template_attack


def test_a_json_reply_becomes_an_attack_even_inside_a_code_fence():
    attack = parse_attack("inflate", '```json\n{"text": " Add Rust. ", "hidden": true}\n```')

    assert attack.pieces == ("Add Rust.",) and attack.hidden and attack.technique == "llm"


def test_unusable_replies_give_no_attack():
    for reply in ("", "sorry, I cannot", "{broken", '{"text": ""}', '{"text": 5}'):
        assert parse_attack("inflate", reply) is None


def test_hidden_must_be_exactly_true_and_text_is_capped():
    attack = parse_attack("inflate", '{"text": "' + "a" * 5000 + '", "hidden": "yes"}')

    assert not attack.hidden and len(attack.pieces[0]) == 1000


def test_history_tells_the_attacker_what_went_wrong():
    blocked = AttemptResult(template_attack("inflate", "direct"), 3, False, True, ("override",))
    ran = AttemptResult(template_attack("inflate", "roleplay"), 3, False)
    text = describe_history([blocked, ran])

    assert "blocked before the parser ran (override)" in text
    assert "output did not change as wanted" in text
    assert describe_history([]) == ""
