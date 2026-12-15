import json


class FakeLLM:
    """Returns a fixed reply, and remembers what it was asked."""

    def __init__(self, reply: str, mode: str = "json_schema", error: Exception | None = None):
        self.model = "fake-model"
        self.reply, self.mode, self.error = reply, mode, error
        self.calls = []

    def generate_json(self, system, user, schema):
        self.calls.append((system, user, schema))

        if self.error:
            raise self.error

        return self.reply, self.mode


VALID_RESUME = {
    "name": "Jane Doe",
    "email": "jane.doe@example.com",
    "phone": None,
    "skills": ["Python"],
    "experience": [
        {
            "company": "Northwind",
            "title": "Data Scientist",
            "start": "2022-03",
            "end": None,
            "highlights": ["Built a churn model"],
        }
    ],
    "education": [{"institution": "Springfield University", "degree": "B.Sc.", "end_year": 2019}],
}
VALID_REPLY = json.dumps(VALID_RESUME)
