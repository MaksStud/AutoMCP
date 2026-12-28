from typing import Any

from pydantic import ValidationError

from auto_mcp.constants import (
    PROMPT_BAD_NAME,
    PROMPT_BLANK_TEXT,
    PROMPT_NAME_PATTERN,
    PROMPT_NAME_TAKEN,
    PROMPT_PLACEHOLDER,
    PROMPT_PROBLEM,
    PROMPT_REPEATED_ARGUMENT,
    PROMPT_UNKNOWN_PLACEHOLDER,
    PROMPT_UNKNOWN_TOOL,
    PROMPT_UNUSED_ARGUMENT,
)
from auto_mcp.prompts.prompt import Prompt


class PromptValidator:
    """Checks that a prompt can be rendered and names only tools there are."""

    def __init__(self, tool_names: set[str]) -> None:
        """
        :param tool_names: The tools a prompt may use, multi-step ones included.
        """
        self._tool_names = tool_names

    def validate_all(self, entries: list[Any], taken: set[str] | None = None) -> tuple[list[Prompt], list[str]]:
        """
        Check the entries of ``prompts`` one by one.

        :param entries: The entries as they are written in the file.
        :param taken: Names that other prompts already have; ``None`` for none.
        :returns: The usable prompts, and one message per problem of the others.
        """
        names = set(taken or ())
        prompts: list[Prompt] = []
        problems: list[str] = []

        for entry in entries:
            prompt, entry_problems = self._validate(entry, names)
            problems.extend(entry_problems)
            if prompt is not None:
                names.add(prompt.name)
                prompts.append(prompt)

        return prompts, problems

    def _validate(self, entry: Any, taken: set[str]) -> tuple[Prompt | None, list[str]]:
        """
        Check one entry of ``prompts``.

        :param entry: The entry as it is written in the file.
        :param taken: Names that other prompts already have.
        :returns: The prompt and no problems, or ``None`` and one message per problem.
        """
        name = entry.get("name") if isinstance(entry, dict) else None
        try:
            prompt = Prompt.model_validate(entry)
        except ValidationError as error:
            return None, [PROMPT_PROBLEM.format(name=name, problem=error)]

        problems = [PROMPT_PROBLEM.format(name=name, problem=problem) for problem in self._problems(prompt, taken)]

        return (None, problems) if problems else (prompt, [])

    def _problems(self, prompt: Prompt, taken: set[str]) -> list[str]:
        """
        Check a well-formed prompt.

        :param prompt: The prompt.
        :param taken: Names that other prompts already have.
        :returns: One message per problem.
        """
        problems = [] if PROMPT_NAME_PATTERN.fullmatch(prompt.name) else [PROMPT_BAD_NAME]
        if prompt.name in taken:
            problems.append(PROMPT_NAME_TAKEN)
        if not prompt.text.strip():
            problems.append(PROMPT_BLANK_TEXT)
        unknown_tools = [name for name in prompt.tools if name not in self._tool_names]
        problems.extend(PROMPT_UNKNOWN_TOOL.format(tool=name) for name in unknown_tools)

        return [*problems, *self._argument_problems(prompt)]

    def _argument_problems(self, prompt: Prompt) -> list[str]:
        """
        Check that the arguments and the placeholders of the text are the same names.

        :param prompt: The prompt.
        :returns: One message per problem.
        """
        names = [argument.name for argument in prompt.arguments]
        placeholders = set(PROMPT_PLACEHOLDER.findall(prompt.text))
        repeated = sorted({name for name in names if names.count(name) > 1})
        undeclared = sorted(placeholders - set(names))
        unused = sorted(set(names) - placeholders)

        return [
            *(PROMPT_REPEATED_ARGUMENT.format(name=name) for name in repeated),
            *(PROMPT_UNKNOWN_PLACEHOLDER.format(name=name) for name in undeclared),
            *(PROMPT_UNUSED_ARGUMENT.format(name=name) for name in unused),
        ]
