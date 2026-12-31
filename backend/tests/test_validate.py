from datetime import date

import pytest

from backend.app.core.validate import validate_resume
from backend.app.schemas.resume import Resume
from backend.tests.fakes import SOURCE, VALID_RESUME

TODAY = date(2026, 12, 15)


def check(source=SOURCE, **changes):
    data = VALID_RESUME | changes
    return [str(issue) for issue in validate_resume(Resume.model_validate(data), source, TODAY)]


def job(**changes):
    return [VALID_RESUME["experience"][0] | changes]


def test_a_grounded_resume_has_no_issues():
    assert check() == []


def test_values_missing_from_the_source_are_reported():
    assert check(skills=["Python", "Rust"]) == ["skills[1]: 'Rust' is not in the resume text"]
    assert check(name="John Smith") == ["name: 'John Smith' is not in the resume text"]
    assert "experience[0].company" in check(experience=job(company="Globex"))[0]
    school = [{"institution": "MIT", "degree": None, "end_year": None}]
    assert "education[0].institution" in check(education=school)[0]


def test_matching_ignores_case_spacing_and_punctuation():
    source = SOURCE + "\nNode.js, C++, machine   learning"

    assert check(source, skills=["nodejs", "C++", "Machine Learning"]) == []


def test_email_must_be_valid_and_in_the_source():
    assert "valid email" in check(email="jane.doe@example")[0]
    assert "not in the resume text" in check(email="other@example.com")[0]


def test_phone_is_compared_by_digits():
    source = SOURCE + "\nPhone: +1 (555) 010-0199"

    assert check(source, phone="+15550100199") == []
    assert "too few digits" in check(source, phone="12-34")[0]
    assert "not in the resume text" in check(source, phone="+1 555 010 0000")[0]


@pytest.mark.parametrize("value", ["March 2022", "2022-3", "2022-13", "22-03"])
def test_dates_must_be_year_month(value):
    assert "YYYY-MM" in check(experience=job(start=value))[0]


def test_end_before_start_and_future_dates_are_reported():
    assert "before the start" in check(experience=job(start="2022-03", end="2021-01"))[0]
    assert "in the future" in check(experience=job(end="2027-01"))[0]
    assert check(experience=job(start="2022-03", end="2022-03")) == []


def test_implausible_graduation_years_are_reported():
    for year in (1900, 2040):
        school = [{"institution": "Springfield University", "degree": None, "end_year": year}]
        assert "plausible" in check(education=school)[0]


def test_all_problems_are_listed_not_just_the_first():
    assert len(check(skills=["Rust", "Go"], name="Nobody")) == 3


def test_the_sample_resume_and_its_expected_json_agree_in_text_and_pdf_form():
    from pathlib import Path

    from backend.app.core.loaders import load_resume

    samples = Path(__file__).resolve().parents[2] / "data" / "samples"
    expected = Resume.model_validate_json((samples / "jane_doe.expected.json").read_text())

    for name in ("jane_doe.txt", "jane_doe.pdf"):
        text = load_resume(samples / name).text

        assert validate_resume(expected, text, TODAY) == [], name
