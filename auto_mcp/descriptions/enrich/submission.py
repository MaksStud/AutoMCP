import json
from typing import Any

from pydantic import BaseModel, Field, field_validator

from auto_mcp.constants import SUBMIT_DESCRIPTION_HELP, SUBMIT_PARAMETERS_HELP, SUBMIT_TOOL_DESCRIPTION, SUBMIT_TOOL_NAME


class Submission(BaseModel):
    """The final descriptions the model hands in with the ``submit`` tool."""

    description: str = Field(description=SUBMIT_DESCRIPTION_HELP)
    parameters: dict[str, str] = Field(default_factory=dict, description=SUBMIT_PARAMETERS_HELP)

    @classmethod
    def tool_definition(cls) -> dict[str, Any]:
        """
        Describe ``submit`` as a tool the model can call.

        :returns: The tool's name, description and the JSON Schema of this model as its parameters.
        """
        return {"name": SUBMIT_TOOL_NAME, "description": SUBMIT_TOOL_DESCRIPTION, "parameters": cls.model_json_schema()}

    @field_validator("description")
    @classmethod
    def _not_blank(cls, description: str) -> str:
        """
        Reject an empty or whitespace-only description.

        :param description: The description the model gave.
        :returns: The description unchanged.
        :raises ValueError: if it is blank.
        """
        if not description.strip():
            raise ValueError("description is blank")

        return description

    @field_validator("parameters", mode="before")
    @classmethod
    def _usable_parameters(cls, raw: Any) -> dict[str, str]:
        """
        Keep only usable parameter descriptions.

        :param raw: An object, or JSON text of one, as some providers send it.
        :returns: Path -> text; values given as ``{"description": text}`` are unwrapped, anything else is dropped.
        """
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                return {}
        if not isinstance(raw, dict):
            return {}

        entries = raw.items()
        texts = {path: value.get("description") if isinstance(value, dict) else value for path, value in entries}
        usable = texts.items()

        return {path: text for path, text in usable if isinstance(text, str) and text.strip()}
