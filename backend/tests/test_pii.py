import pytest

from backend.app.core.pii import PiiMasker
from backend.app.schemas.resume import Resume
from backend.tests.fakes import VALID_RESUME

TEXT = """Jane Doe
jane.doe@example.com | +1 (555) 010-0199 | linkedin.com/in/janedoe
Portfolio: https://janedoe.dev/work.
Data Scientist, Northwind  Mar 2022 - Present
"""


def test_email_phone_links_and_name_are_masked():
    masker = PiiMasker()
    masked = masker.mask(TEXT)

    for value in ("Jane Doe", "jane.doe@example.com", "555", "linkedin.com", "janedoe.dev"):
        assert value not in masked, value

    assert masked.startswith("NAME_1\nEMAIL_1 | PHONE_1 | URL_1\nPortfolio: URL_2.")
    assert "Data Scientist, Northwind  Mar 2022 - Present" in masked


def test_masked_text_is_restored_exactly():
    masker = PiiMasker()

    assert masker.restore(masker.mask(TEXT)) == TEXT


def test_same_value_gets_the_same_placeholder_in_any_case():
    masker = PiiMasker()
    masked = masker.mask("Jane Doe\na@x.io and A@X.IO and a@x.io")

    assert masked.count("EMAIL_1") == 3 and "EMAIL_2" not in masked


@pytest.mark.parametrize(
    "phone",
    [
        "+91 98765 43210",
        "98765-43210",
        "(555) 123-4567",
        "+1 555 010 0199",
        "555.123.4567",
        "+44 20 7946 0958",
    ],
)
def test_common_phone_formats_are_masked(phone):
    masked = PiiMasker().mask(f"Call me: {phone} anytime")

    assert masked == "Call me: PHONE_1 anytime"


@pytest.mark.parametrize(
    "line",
    [
        "2019 - 2022",
        "2019-07 - 2022-02",
        "Mar 2022 - Present",
        "03/2019 - 06/2021",
        "Score 87.5 of 100",
    ],
)
def test_dates_and_numbers_are_not_masked(line):
    assert PiiMasker().mask(f"Jane Doe\n{line}").endswith(f"\n{line}")


def test_only_a_name_like_first_line_is_masked_as_a_name():
    for first in (
        "RESUME",
        "Curriculum Vitae of 2024",
        "jane@x.io",
        "Senior Data Scientist at Northwind Analytics",
    ):
        assert "NAME_1" not in PiiMasker().mask(f"{first}\nPython")

    assert PiiMasker().mask("\n\n  Aarav  Sharma  \nPython").strip().startswith("NAME_1")


def test_counts_never_contain_values():
    masker = PiiMasker()
    masker.mask(TEXT)

    assert masker.counts() == {"NAME": 1, "EMAIL": 1, "PHONE": 1, "URL": 3 - 1}
    assert "jane" not in str(masker.counts())


def test_scrub_hides_known_values_in_other_text():
    masker = PiiMasker()
    masker.mask(TEXT)

    assert (
        masker.scrub("name: 'JANE DOE' bad, jane.doe@example.com") == "name: 'NAME_1' bad, EMAIL_1"
    )


def test_restore_resume_fills_name_email_and_phone_only():
    masker = PiiMasker()
    masker.mask(TEXT)
    data = VALID_RESUME | {"name": "NAME_1", "email": "EMAIL_1", "phone": "PHONE_1"}
    data["skills"] = ["Python", "call PHONE_1"]
    restored = masker.restore_resume(Resume.model_validate(data))

    assert restored.name == "Jane Doe" and restored.email == "jane.doe@example.com"
    assert restored.phone == "+1 (555) 010-0199"
    assert restored.skills[1] == "call PHONE_1"  # not put back by us


def test_missing_contact_fields_stay_missing():
    masker = PiiMasker()
    restored = masker.restore_resume(Resume.model_validate(VALID_RESUME))

    assert restored.phone is None and restored.name == "Jane Doe"


def test_unknown_placeholders_are_left_alone():
    assert PiiMasker().restore("EMAIL_9 and PHONE_1") == "EMAIL_9 and PHONE_1"


def test_model_cannot_replace_a_name_that_was_masked():
    from backend.app.core.pii import PiiMasker
    from backend.app.schemas.resume import Resume

    masker = PiiMasker()
    masker.mask("Jane Doe\njane@example.com\nSkills: Python\n")
    forged = Resume(name="John Smith", email="EMAIL_1", phone=None, skills=["Python"],
                    experience=[], education=[])  # fmt: skip
    restored = masker.pin_name(masker.restore_resume(forged))
    assert restored.name == "Jane Doe" and restored.email == "jane@example.com"
