from typing import Any

from pydantic import BaseModel, Field

from auto_mcp.constants import (
    PROMPT_ARGUMENT_NOT_GIVEN,
    PROMPT_ARGUMENTS_HELP,
    PROMPT_ARGUMENTS_NOT_TEXT,
    PROMPT_DESCRIPTION_HELP,
    PROMPT_MISSING_ARGUMENTS,
    PROMPT_NAME_HELP,
    PROMPT_PLACEHOLDER,
    PROMPT_TEXT_HELP,
    PROMPT_TOOLS_HELP,
)


class PromptArgument(BaseModel):
    """A value the person fills in when starting a prompt."""

    name: str
    description: str = ""
    required: bool = False


class Prompt(BaseModel):
    """A ready-made request that the person, not the model, starts."""

    name: str = Field(description=PROMPT_NAME_HELP)
    description: str = Field(default="", description=PROMPT_DESCRIPTION_HELP)
    arguments: list[PromptArgument] = Field(default_factory=list, description=PROMPT_ARGUMENTS_HELP)
    tools: list[str] = Field(default_factory=list, description=PROMPT_TOOLS_HELP)
    text: str = Field(description=PROMPT_TEXT_HELP)

    def listing(self) -> dict[str, Any]:
        """
        Describe the prompt for ``prompts/list``.

        :returns: The fields the client shows to the person.
        """
        return self.model_dump(include={"name", "description", "arguments"})

    def argument_problems(self, values: Any) -> list[str]:
        """
        Check the values given for the arguments.

        :param values: What the client sent as ``arguments``.
        :returns: One message per problem; empty if the prompt can be rendered.
        """
        if not isinstance(values, dict) or not all(isinstance(value, str) for value in values.values()):
            return [PROMPT_ARGUMENTS_NOT_TEXT]

        missing = [argument.name for argument in self.arguments if argument.required and not values.get(argument.name)]

        return [PROMPT_MISSING_ARGUMENTS.format(names=", ".join(missing))] if missing else []

    def render(self, values: dict[str, str]) -> str:
        """
        Put the values into the text, in one pass so that a value is never read as a placeholder.

        :param values: Argument name -> its value, already checked.
        :returns: The request for the model.
        """
        return PROMPT_PLACEHOLDER.sub(lambda match: values.get(match[1]) or PROMPT_ARGUMENT_NOT_GIVEN, self.text)
