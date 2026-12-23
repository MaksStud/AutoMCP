from typing import Any

from pydantic import BaseModel, Field, field_validator

from auto_mcp.constants import INVALID_STEP_ID, STEP_ID_PATTERN
from auto_mcp.multi_step.references import INPUT
from auto_mcp.openapi.tools import BaseTool


class Step(BaseModel):
    """One API call of a multi-step tool."""

    id: str
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def _usable_in_references(cls, step_id: str) -> str:
        """
        Accept only an id that a reference can name.

        :param step_id: The id of the step.
        :returns: The id unchanged.
        :raises ValueError: if it has other characters than letters, digits and ``_``, or is ``input``.
        """
        if step_id == INPUT or not STEP_ID_PATTERN.fullmatch(step_id):
            raise ValueError(INVALID_STEP_ID.format(id=step_id))

        return step_id


class MultiStepTool(BaseTool):
    """A tool that runs several API tools one after another."""

    steps: list[Step] = Field(min_length=1, exclude=True)
    output: dict[str, Any] | None = Field(default=None, exclude=True)
