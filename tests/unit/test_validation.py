import pytest
from jsonschema.exceptions import SchemaError

from auto_mcp.openapi.validation import ArgumentsValidator

SCHEMA = {
    "type": "object",
    "properties": {"petId": {"type": "integer"}, "status": {"enum": ["available", "sold"]}},
    "required": ["petId"],
}


def test_valid_arguments_have_no_problems() -> None:
    """Valid arguments produce an empty list."""
    assert ArgumentsValidator(SCHEMA).validate({"petId": 1, "status": "sold"}) == []


def test_missing_required_argument_is_reported() -> None:
    """A missing required property is reported at the root."""
    problems = ArgumentsValidator(SCHEMA).validate({})

    assert problems == ["(root): 'petId' is a required property"]


def test_all_problems_are_collected_with_their_paths() -> None:
    """Every violation is listed, each with the path to the offending value."""
    problems = ArgumentsValidator(SCHEMA).validate({"petId": "x", "status": "gone"})

    assert sorted(problem.split(":")[0] for problem in problems) == ["petId", "status"]


def test_invalid_schema_is_rejected_at_construction() -> None:
    """A broken schema fails early instead of at the first call."""
    with pytest.raises(SchemaError):
        ArgumentsValidator({"type": "nonsense"})
