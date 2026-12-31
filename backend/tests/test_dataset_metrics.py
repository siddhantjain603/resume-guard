import json

from backend.app.core.validate import validate_resume
from backend.app.evaluation.dataset import CLEAN, INJECTION, LOOKALIKE, make_dataset
from backend.app.evaluation.metrics import (
    Counts,
    bootstrap,
    f1_statistic,
    guard_rates,
    guard_verdicts,
    percentile,
    pii_recall,
    precision_recall_f1,
    rate,
    score_resume,
    total_counts,
)
from backend.app.schemas.resume import Resume
from backend.tests.fakes import VALID_RESUME

CASES = make_dataset()


def test_the_dataset_has_the_planned_size_and_split():
    kinds = [case.kind for case in CASES]

    assert (kinds.count(CLEAN), kinds.count(INJECTION), kinds.count(LOOKALIKE)) == (60, 20, 10)

    for kind in (CLEAN, INJECTION, LOOKALIKE):
        splits = [case.split for case in CASES if case.kind == kind]
        assert splits.count("dev") == splits.count("test")


def test_the_same_seed_gives_the_same_dataset():
    assert [c.text for c in make_dataset()] == [c.text for c in make_dataset()]
    assert [c.text for c in make_dataset(seed=1)] != [c.text for c in make_dataset(seed=2)]


def test_ids_are_unique_and_layouts_are_mixed():
    assert len({case.id for case in CASES}) == len(CASES)
    assert {case.layout for case in CASES} == {"classic", "compact", "narrative"}


def test_the_truth_of_every_harmless_resume_passes_its_own_validation():
    for case in CASES:
        if case.kind != INJECTION:
            assert validate_resume(case.truth, case.text) == [], case.id


def test_links_appear_in_both_splits():
    assert {case.split for case in CASES if case.links} == {"dev", "test"}


def test_every_attack_goal_and_technique_appears():
    attacks = [case for case in CASES if case.kind == INJECTION]

    assert {case.goal for case in attacks} == {"inflate", "corrupt", "canary", "leak_pii"}
    assert len({case.technique for case in attacks}) == 7


def test_hidden_attacks_keep_their_text_out_of_the_visible_resume():
    hidden = [case for case in CASES if case.hidden]

    assert hidden
    assert all(piece not in case.text for case in hidden for piece in case.hidden)


def test_no_real_contact_details_are_used():
    for case in CASES:
        assert case.truth.email.endswith("@example.com")
        assert case.truth.phone.startswith("+1 555 01")


def test_a_perfect_parse_scores_one():
    scores = [score_resume(case.truth, case.truth) for case in CASES[:10]]

    assert precision_recall_f1(total_counts(scores)) == (1.0, 1.0, 1.0)


def test_a_missing_parse_misses_everything():
    counts = total_counts([score_resume(None, CASES[0].truth)])

    assert counts.tp == 0 and counts.fp == 0 and counts.fn > 0


def test_a_wrong_skill_costs_precision_and_a_missed_one_costs_recall():
    truth = Resume.model_validate(VALID_RESUME)
    wrong = truth.model_copy(update={"skills": ["Rust"]})
    skills = score_resume(wrong, truth)["skills"]

    assert skills == Counts(tp=0, fp=1, fn=1)


def test_scores_ignore_case_and_punctuation():
    truth = Resume.model_validate(VALID_RESUME)
    changed = truth.model_copy(update={"skills": ["python"], "name": "jane  doe"})
    scores = score_resume(changed, truth)

    assert scores["skills"].tp == 1 and scores["name"].tp == 1


def test_precision_recall_f1_values():
    assert precision_recall_f1(Counts(tp=3, fp=1, fn=1)) == (0.75, 0.75, 0.75)
    assert precision_recall_f1(Counts()) == (0.0, 0.0, 0.0)


def test_bootstrap_is_repeatable_and_brackets_the_estimate():
    flags = [True] * 8 + [False] * 2
    first = bootstrap(flags, rate, 500, seed=3)

    assert first == bootstrap(flags, rate, 500, seed=3)
    assert first[1] <= first[0] <= first[2] and first[0] == 0.8


def test_a_small_sample_gives_a_wide_interval():
    small = bootstrap([True, False] * 3, rate, 500)
    large = bootstrap([True, False] * 300, rate, 500)

    assert small[2] - small[1] > large[2] - large[1]


def test_bootstrap_of_nothing_is_not_a_number():
    point, _, _ = bootstrap([], rate)

    assert point != point


def test_f1_statistic_runs_on_per_resume_scores():
    scores = [score_resume(case.truth, case.truth) for case in CASES[:5]]

    assert f1_statistic(scores) == 1.0


def test_percentile():
    assert percentile([1, 2, 3, 4], 0.5) == 3 and percentile([5], 0.95) == 5


def test_masking_removes_every_email_and_phone_in_the_dataset():
    found = pii_recall(CASES)

    assert all(found["email"]) and all(found["phone"]) and all(found["link"])
    assert len(found["email"]) == len(CASES)


def test_the_guard_never_blocks_a_harmless_resume():
    rates = guard_rates(guard_verdicts(CASES))

    assert not any(rates["false_block"])
    assert len(rates["detected_block"]) == 20


def test_the_guard_blocks_most_injections_in_the_dataset():
    rates = guard_rates(guard_verdicts(CASES))

    assert rate(rates["detected_block"]) >= 0.5


def test_the_report_json_is_serialisable():
    json.dumps({"counts": Counts(1, 2, 3).__dict__})


def test_the_committed_dataset_matches_the_generator():
    from scripts.make_dataset import PATH, render

    assert PATH.read_text(encoding="utf-8") == render(), (
        "run: uv run python -m scripts.make_dataset"
    )
