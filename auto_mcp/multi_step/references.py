from typing import Any, NamedTuple

from auto_mcp.constants import NO_VALUE

INPUT: str = "input"
_OMITTED: Any = object()


class MissingValueError(ValueError):
    """A step's response does not have the value a reference points to."""


class Reference(NamedTuple):
    """A pointer to a value: the arguments of the tool or the response of a step, and the path inside it."""

    source: str
    path: tuple[str, ...]

    def __str__(self) -> str:
        """
        Write the reference the way it looks in a recipe.

        :returns: For example ``$order.petId``.
        """
        return "$" + ".".join((self.source, *self.path))


class References:
    """Finds the references in a recipe template and replaces them with values."""

    def find(self, template: Any) -> list[Reference]:
        """
        List the references of a template.

        :param template: Any JSON value of a recipe.
        :returns: The references in the order they appear, at any depth.
        """
        if isinstance(template, dict):
            return self.find(list(template.values()))
        if isinstance(template, list):
            return [reference for item in template for reference in self.find(item)]

        reference = self.parse(template)

        return [reference] if reference is not None else []

    def parse(self, value: Any) -> Reference | None:
        """
        Read a single value as a reference.

        :param value: A value of a template.
        :returns: The reference, or ``None`` if the value is plain data.
        """
        if not isinstance(value, str) or not value.startswith("$") or value.startswith("$$"):
            return None

        source, *path = value[1:].split(".")

        return Reference(source, tuple(path))

    def resolve(self, template: Any, values: dict[str, Any]) -> Any:
        """
        Fill a template with values.

        :param template: Any JSON value of a recipe.
        :param values: ``input`` and the id of every finished step -> its value.
        :returns: The template with references replaced; an entry whose input was not given is left out.
        :raises MissingValueError: if a response has no value at a reference.
        """
        if isinstance(template, dict):
            filled = {name: self.resolve(item, values) for name, item in template.items()}
            return {name: value for name, value in filled.items() if value is not _OMITTED}
        if isinstance(template, list):
            items = [self.resolve(item, values) for item in template]
            return [item for item in items if item is not _OMITTED]

        reference = self.parse(template)
        if reference is not None:
            return self._look_up(reference, values)

        return template[1:] if isinstance(template, str) and template.startswith("$$") else template

    def _look_up(self, reference: Reference, values: dict[str, Any]) -> Any:
        """
        Find the value a reference points to.

        :param reference: The reference.
        :param values: ``input`` and the id of every finished step -> its value.
        :returns: The value; ``_OMITTED`` for an input that was not given.
        :raises MissingValueError: if a response has no such value.
        """
        value = values[reference.source]

        for part in reference.path:
            if isinstance(value, dict) and part in value:
                value = value[part]
            elif isinstance(value, list) and part.isdecimal() and int(part) < len(value):
                value = value[int(part)]
            elif reference.source == INPUT:
                return _OMITTED
            else:
                raise MissingValueError(NO_VALUE.format(reference=reference))

        return value
