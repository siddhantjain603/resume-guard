import json

from backend.app.core import llm as llm_module
from backend.app.evaluation.dataset import make_dataset
from scripts import evaluate


class OracleLLM:
    """Answers with the ground truth of whichever dataset resume it is shown."""

    model = "oracle"

    def __init__(self):
        self.cases = make_dataset()

    def generate_json(self, system, user, schema):
        return json.dumps(self.answer(user)), "json_schema"

    def answer(self, user):
        # With masking on, the model sees placeholders, so find the case by its first skill line.
        for case in self.cases:
            if (
                all(skill in user for skill in case.truth.skills)
                and case.truth.experience[0].company in user
            ):
                return case.truth.model_dump()

        raise AssertionError("no matching case")


def test_the_model_report_runs_end_to_end_with_a_stand_in_model(monkeypatch):
    monkeypatch.setattr(llm_module, "GroqJson", OracleLLM)
    cases = [c for c in make_dataset() if c.split == "dev" and c.kind == "clean"][:4]

    data, lines = evaluate.model_section(cases, [0], pause=0)

    assert data["L0"]["n"] == 4 and data["L0"]["errors"] == 0
    assert data["L0"]["f1"][0] == 1.0  # the stand-in is perfect, so this checks the plumbing
    assert any("L0" in line for line in lines)
