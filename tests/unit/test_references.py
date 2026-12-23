from typing import Any

import pytest

from auto_mcp.multi_step.references import MissingValueError, Reference, References

VALUES: dict[str, Any] = {"input": {"id": 7}, "pets": [{"id": 1, "tag": None}]}


@pytest.mark.parametrize(
    ("template", "expected"),
    [
        ("$input.id", 7),
        ("$pets", VALUES["pets"]),
        ("$pets.0.id", 1),
        ("$pets.0.tag", None),
        ({"body": {"ids": ["$pets.0.id", 5]}}, {"body": {"ids": [1, 5]}}),
        ("$$5", "$5"),
        ("cost $5", "cost $5"),
        ({"a": "$input.none", "b": 1}, {"b": 1}),
        (["$input.none", 1], [1]),
    ],
)
def test_resolve(template: Any, expected: Any) -> None:
    """References become values, an input that was not given disappears, the rest stays as it is."""
    assert References().resolve(template, VALUES) == expected


@pytest.mark.parametrize("reference", ["$pets.3.id", "$pets.0.none", "$pets.id", "$pets.0.id.deeper"])
def test_missing_value_of_a_step_is_an_error(reference: str) -> None:
    """A response without the expected value is reported with the reference."""
    with pytest.raises(MissingValueError) as error:
        References().resolve({"a": reference}, VALUES)

    assert reference in str(error.value)


def test_find_lists_references_at_any_depth() -> None:
    """Escaped and plain strings are not references."""
    template = {"a": "$order.petId", "b": ["$input.x", "$$no", "no"], "c": 1}

    assert References().find(template) == [Reference("order", ("petId",)), Reference("input", ("x",))]
