"""The structure every parsed resume must follow.

Every field is required, and a missing value is null. This is what strict JSON schema
mode needs, and it makes "the model left it out" and "the resume has none" look the same.
"""

from pydantic import BaseModel, ConfigDict


class Experience(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company: str
    title: str
    start: str | None  # YYYY-MM
    end: str | None  # YYYY-MM, or null for a current job
    highlights: list[str]


class Education(BaseModel):
    model_config = ConfigDict(extra="forbid")

    institution: str
    degree: str | None
    end_year: int | None


class Resume(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None
    email: str | None
    phone: str | None
    skills: list[str]
    experience: list[Experience]
    education: list[Education]


def strict_schema() -> dict:
    """JSON schema for the API, with every $ref replaced by its definition.

    Providers differ in how well they follow references, so none are left.
    """
    schema = Resume.model_json_schema()
    definitions = schema.pop("$defs", {})

    def inline(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return inline(definitions[node["$ref"].split("/")[-1]])

            result = {}

            for key, value in node.items():
                if key == "title":  # a label that Pydantic adds, not a field
                    continue

                if key == "properties":  # field names are kept, even one called "title"
                    value = {name: inline(sub) for name, sub in value.items()}
                else:
                    value = inline(value)

                result[key] = value

            return result

        if isinstance(node, list):
            return [inline(item) for item in node]

        return node

    return inline(schema)
