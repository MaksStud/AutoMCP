from langchain_core.exceptions import OutputParserException

from auto_mcp.descriptions.enrich.arguments import ArgumentPlanner, ArgumentSets
from auto_mcp.descriptions.enrich.prompts import PromptBuilder
from tests.unit.enrich_helpers import NO_PARAMETERS, make_llm, make_tool
from tests.unit.fakes import FakeModel


def make_planner(model: FakeModel, samples: dict[str, list[dict[str, object]]] | None = None) -> ArgumentPlanner:
    """
    Create a planner on top of a fake model.

    :param model: The fake model.
    :param samples: Argument sets given by the user.
    :returns: The planner.
    """
    return ArgumentPlanner(make_llm(model), samples or {}, PromptBuilder())


async def test_user_samples_come_first_and_are_capped() -> None:
    """Samples are used as given, at most ``max_calls`` of them, without asking the model."""
    model = FakeModel([])
    planner = make_planner(model, {"getPet": [{"petId": 1}, {"petId": 2}, {"petId": 3}]})

    sets = await planner.plan(make_tool(), [], max_calls=2)

    assert sets == [{"petId": 1}, {"petId": 2}]
    assert model.calls == []


async def test_spec_values_are_used_for_required_parameters() -> None:
    """``example``, ``default`` and ``enum`` give the arguments, so the model is not asked."""
    schema = {
        "type": "object",
        "properties": {"a": {"type": "integer", "example": 7}, "b": {"type": "string", "enum": ["x", "y"]}, "c": {"type": "string", "default": "d"}},
        "required": ["a", "b", "c"],
    }
    model = FakeModel([])
    planner = make_planner(model)

    sets = await planner.plan(make_tool(schema=schema), [], max_calls=3)

    assert sets == [{"a": 7, "b": "x", "c": "d"}]
    assert not planner.needs_model(make_tool(schema=schema))
    assert model.calls == []


async def test_tool_without_required_parameters_is_called_with_no_arguments() -> None:
    """A tool without required parameters needs no model and is tried with ``{}``."""
    planner = make_planner(FakeModel([]))

    assert await planner.plan(make_tool(schema=NO_PARAMETERS), [], max_calls=3) == [{}]


async def test_model_is_asked_with_the_observations_and_bad_sets_are_dropped() -> None:
    """Without samples or spec values the model proposes sets; text that is not valid arguments is dropped."""
    model = FakeModel([ArgumentSets(sets=['{"petId": 10}', "not json", '{"petId": "x"}', "[1]", '{"petId": 11}', '{"petId": 12}'])])
    planner = make_planner(model)

    sets = await planner.plan(make_tool(), ['HTTP 200 [{"id": 10}]'], max_calls=2)

    assert sets == [{"petId": 10}, {"petId": 11}]
    assert model.schemas == [ArgumentSets]
    assert '{"id": 10}' in model.prompt()


async def test_model_failure_gives_no_sets() -> None:
    """A model answer that cannot be parsed means the tool is not called, not a crash."""
    planner = make_planner(FakeModel([OutputParserException("bad")]))

    assert await planner.plan(make_tool(), [], max_calls=3) == []
