import pytest
from langchain_core.exceptions import OutputParserException
from pydantic import ValidationError

from auto_mcp.descriptions.enrich.prompts import PromptBuilder
from auto_mcp.descriptions.enrich.submission import Submission
from auto_mcp.descriptions.enrich.writer import DescriptionWriter
from tests.unit.enrich_helpers import make_llm, make_tool, submission
from tests.unit.fakes import FakeModel


async def test_one_structured_request_gives_the_descriptions() -> None:
    """The writer asks once for a ``Submission`` and shows the model the real calls."""
    model = FakeModel([submission()])

    result = await DescriptionWriter(make_llm(model), PromptBuilder()).write(make_tool(), ["Arguments: {}\nHTTP 200\nok"])

    assert result == submission()
    assert model.schemas == [Submission]
    assert "HTTP 200" in model.prompt()


async def test_tool_that_was_not_called_is_described_from_the_schema() -> None:
    """Without calls the request says so."""
    model = FakeModel([submission()])

    await DescriptionWriter(make_llm(model), PromptBuilder()).write(make_tool(), [])

    assert "not called" in model.prompt()


@pytest.mark.parametrize("error", [OutputParserException("bad"), ValidationError.from_exception_data("Submission", [])])
async def test_invalid_answer_gives_none(error: Exception) -> None:
    """An answer that does not parse into a ``Submission`` skips the tool."""
    result = await DescriptionWriter(make_llm(FakeModel([error])), PromptBuilder()).write(make_tool(), [])

    assert result is None


def test_blank_description_is_rejected() -> None:
    """A whitespace-only description is not a valid answer."""
    with pytest.raises(ValidationError):
        Submission.model_validate({"description": "  ", "access": "read"})


def test_parameters_are_normalised() -> None:
    """Parameter texts sent as objects or as JSON text are unwrapped; anything else is dropped."""
    wrapped = Submission.model_validate({"description": "d", "access": "read", "parameters": {"petId": {"description": "Pet id"}, "x": 5}})
    as_text = Submission.model_validate({"description": "d", "access": "read", "parameters": '{"petId": "Pet id"}'})

    assert wrapped.parameters == {"petId": "Pet id"}
    assert as_text.parameters == {"petId": "Pet id"}
