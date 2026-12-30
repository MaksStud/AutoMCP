import asyncio
import json
import logging
import sys

from pydantic import BaseModel, Field

from auto_mcp.constants import (
    BLANK_TASK,
    NO_DESCRIPTION,
    NO_PROMPTS,
    NO_TOOLS_FOR_PROMPTS,
    PROMPT_OFFER,
    PROMPT_REASON_HELP,
    PROMPT_REQUEST,
    PROMPT_TASK,
    PROMPT_TASK_FAILED,
    PROMPT_TOOL_BRIEF,
    PROMPTS_INSTRUCTIONS,
    TASK_NO_ANSWER,
    UNKNOWN_SKIP_TOOL,
)
from auto_mcp.llm.service import LLMService
from auto_mcp.multi_step.tool import MultiStepTool
from auto_mcp.openapi.tools import BaseTool, Tool
from auto_mcp.prompts.prompt import Prompt
from auto_mcp.prompts.validator import PromptValidator
from auto_mcp.tools_file.file import ToolsFile

logger = logging.getLogger("auto_mcp")


class PromptsAnswer(BaseModel):
    """The answer of the model."""

    prompts: list[Prompt] = Field(default_factory=list)
    reason: str = Field(default="", description=PROMPT_REASON_HELP)


class PromptService:
    """Lets an LLM write prompts for the tools and saves the usable ones."""

    def __init__(self, llm: LLMService, file: ToolsFile) -> None:
        """
        :param llm: The chat model that writes the prompts.
        :param file: The tools file to save them in.
        """
        self._llm = llm
        self._file = file

    def run(
        self, tools: list[BaseTool], allow_methods: set[str], skip_tools: set[str], refresh: bool, max_prompts: int, tasks: list[str]
    ) -> int:
        """
        Generate prompts: one per task, or those the model offers itself if there are no tasks.

        :param tools: The API tools and the multi-step ones.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools a prompt may use.
        :param skip_tools: Names of tools that must not be used.
        :param refresh: Replace the saved prompts instead of adding to them.
        :param max_prompts: How many new prompts to save at most when there are no tasks.
        :param tasks: What the new prompts must do.
        :returns: How many prompts were saved.
        :raises SystemExit: if a task is blank, ``skip_tools`` names an unknown tool, no tool may be used, or the model gave nothing usable.
        """
        unknown = skip_tools - {tool.name for tool in tools}
        if unknown:
            sys.exit(UNKNOWN_SKIP_TOOL.format(names=", ".join(sorted(unknown))))
        if not all(task.strip() for task in tasks):
            sys.exit(BLANK_TASK)
        offered = self._offered(tools, allow_methods, skip_tools)
        if not offered:
            sys.exit(NO_TOOLS_FOR_PROMPTS)

        kept = [] if refresh else self._file.read_prompts()
        names = {str(entry.get("name")) for entry in kept if isinstance(entry, dict)}
        prompts = asyncio.run(self._generate(offered, names, max_prompts, tasks))
        if not prompts:
            sys.exit(NO_PROMPTS)
        self._file.write_prompts([*kept, *(prompt.model_dump() for prompt in prompts)])

        return len(prompts)

    def _offered(self, tools: list[BaseTool], allow_methods: set[str], skip_tools: set[str]) -> list[BaseTool]:
        """
        Choose the tools a prompt may use.

        :param tools: The API tools and the multi-step ones.
        :param allow_methods: Lower-case methods, besides ``get``, that are allowed.
        :param skip_tools: Names of tools that must not be used.
        :returns: The allowed API tools, and the multi-step tools that use only those.
        """
        methods = {"get", *allow_methods}
        api_tools = [tool for tool in tools if isinstance(tool, Tool) and tool.method in methods and tool.name not in skip_tools]
        allowed = {tool.name for tool in api_tools}
        multi_step = [tool for tool in tools if isinstance(tool, MultiStepTool) and tool.name not in skip_tools]

        return [*api_tools, *(tool for tool in multi_step if {step.tool for step in tool.steps} <= allowed)]

    async def _generate(self, offered: list[BaseTool], names: set[str], max_prompts: int, tasks: list[str]) -> list[Prompt]:
        """
        Ask for the prompts, once per task or once for all.

        :param offered: The tools a prompt may use.
        :param names: The prompts there already are.
        :param max_prompts: How many prompts to take when there are no tasks.
        :param tasks: What the prompts must do.
        :returns: The usable prompts.
        """
        if not tasks:
            prompts, _ = await self._ask(PROMPT_OFFER.format(count=max_prompts), offered, names)
            return prompts[:max_prompts]

        prompts: list[Prompt] = []
        for task in tasks:
            taken = names | {prompt.name for prompt in prompts}
            made, reason = await self._ask(PROMPT_TASK.format(task=task), offered, taken)
            if not made:
                logger.warning(PROMPT_TASK_FAILED.format(task=task, reason=reason or TASK_NO_ANSWER))
            prompts.extend(made[:1])

        return prompts

    async def _ask(self, goal: str, offered: list[BaseTool], taken: set[str]) -> tuple[list[Prompt], str]:
        """
        Make one request, and warn about the prompts that cannot be used.

        :param goal: What to write.
        :param offered: The tools a prompt may use.
        :param taken: Names that are already in use.
        :returns: The usable prompts, and why there are none in the words of the model.
        """
        briefs = "\n\n".join(self._brief(tool) for tool in offered)
        request = PROMPT_REQUEST.format(goal=goal, tools=briefs, names=", ".join(sorted(taken)) or NO_DESCRIPTION)
        answer = await self._llm.ask(PromptsAnswer, PROMPTS_INSTRUCTIONS, request)
        if answer is None:
            return [], ""

        validator = PromptValidator({tool.name for tool in offered})
        prompts, problems = validator.validate_all([prompt.model_dump() for prompt in answer.prompts], taken)
        for problem in problems:
            logger.warning(problem)

        return prompts, answer.reason

    def _brief(self, tool: BaseTool) -> str:
        """
        Describe a tool to the model.

        :param tool: The tool.
        :returns: Its name, description and input schema as text.
        """
        return PROMPT_TOOL_BRIEF.format(name=tool.name, description=tool.description or NO_DESCRIPTION, schema=json.dumps(tool.input_schema))
