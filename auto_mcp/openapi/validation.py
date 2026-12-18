from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError


class ArgumentsValidator:
    """Validate tool call arguments against the tool's JSON Schema (``inputSchema``)."""

    _validator: Draft202012Validator

    def __init__(self, schema: dict[str, Any]) -> None:
        """
        Compile the schema once so that every call only runs the check.

        :param schema: The tool's ``inputSchema``.
        :raises jsonschema.SchemaError: If the schema itself is invalid.
        """
        Draft202012Validator.check_schema(schema)
        self._validator = Draft202012Validator(schema)

    def validate(self, arguments: Any) -> list[str]:
        """
        Check the arguments against the schema and collect all problems.

        :param arguments: Argument values given by the LLM.
        :returns: One ``path: reason`` message per problem; empty if the arguments are valid.
        """
        errors = self._validator.iter_errors(arguments)

        return [self._format(error) for error in errors]

    @staticmethod
    def _format(error: ValidationError) -> str:
        """
        Turn a schema violation into a single readable line.

        :param error: The violation reported by the validator.
        :returns: The dotted path to the offending value and the reason, as ``path: reason``.
        """
        path = ".".join(str(part) for part in error.path) or "(root)"

        return f"{path}: {error.message}"
