import pytest
from pydantic import ValidationError

from backend.app.schemas.resume import Resume, strict_schema
from backend.tests.fakes import VALID_RESUME


def walk(node):
    """Every object node in a schema."""
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item)


def test_valid_resume_is_accepted():
    assert Resume.model_validate(VALID_RESUME).experience[0].end is None


@pytest.mark.parametrize("missing", ["name", "skills", "experience"])
def test_every_field_is_required(missing):
    data = {k: v for k, v in VALID_RESUME.items() if k != missing}

    with pytest.raises(ValidationError):
        Resume.model_validate(data)


def test_extra_fields_are_rejected():
    with pytest.raises(ValidationError):
        Resume.model_validate(VALID_RESUME | {"salary": 1})


def test_wrong_types_are_rejected():
    bad = VALID_RESUME | {"education": [{"institution": "X", "degree": None, "end_year": "soon"}]}

    with pytest.raises(ValidationError):
        Resume.model_validate(bad)


def test_strict_schema_has_no_references_and_closes_every_object():
    schema = strict_schema()

    assert "$ref" not in str(schema) and "$defs" not in schema

    objects = [node for node in walk(schema) if node.get("type") == "object"]

    assert len(objects) == 3
    for node in objects:
        assert node["additionalProperties"] is False
        assert set(node["required"]) == set(node["properties"])


def test_a_field_named_title_survives_cleaning():
    experience = strict_schema()["properties"]["experience"]["items"]

    assert "title" in experience["properties"]
    assert "title" in experience["required"]
