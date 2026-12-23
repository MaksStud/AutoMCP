import asyncio
import json
import logging
import sys
from typing import Any

from auto_mcp.constants import (
    MULTI_STEP_INSTRUCTIONS,
    MULTI_STEP_REQUEST,
    MULTI_STEP_TOOL_BRIEF,
    NO_DESCRIPTION,
    NO_MULTI_STEP_TOOLS,
    NO_TOOLS_TO_COMBINE,
    RECIPE_PROBLEM,
    RECIPE_TOO_SHORT,
    UNKNOWN_RESPONSE,
    UNKNOWN_SKIP_TOOL,
)
from auto_mcp.llm.service import LLMService
from auto_mcp.multi_step.drafts import RecipeAssembler, RecipeDraft, RecipeDrafts
from auto_mcp.multi_step.validator import RecipeValidator
from auto_mcp.openapi.tools import Tool
from auto_mcp.tools_file.file import ToolsFile

logger = logging.getLogger("auto_mcp")


class MultiStepService:
    """Lets an LLM combine the API tools into multi-step ones and saves those that can run."""

    def __init__(self, llm: LLMService, file: ToolsFile) -> None:
        """
        :param llm: The chat model that writes the recipes.
        :param file: The tools file to save them in.
        """
        self._llm = llm
        self._file = file

    def run(self, tools: list[Tool], allow_methods: set[str], skip_tools: set[str], refresh: bool, max_tools: int) -> int:
        """
        Generate multi-step tools with one request to the model.

        :param tools: The API tools.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools may be used in steps.
        :param skip_tools: Names of tools that must not be used.
        :param refresh: Replace the saved multi-step tools instead of adding to them.
        :param max_tools: How many new tools to save at most.
        :returns: How many tools were saved.
        :raises SystemExit: if ``skip_tools`` names an unknown tool, no tool may be used, or the model gave nothing usable.
        """
        unknown = skip_tools - {tool.name for tool in tools}
        if unknown:
            sys.exit(UNKNOWN_SKIP_TOOL.format(names=", ".join(sorted(unknown))))

        offered = [tool for tool in tools if tool.name not in skip_tools and (tool.method == "get" or tool.method in allow_methods)]
        if not offered:
            sys.exit(NO_TOOLS_TO_COMBINE)

        kept = [] if refresh else self._file.read_recipes()
        kept_names = {str(entry.get("name")) for entry in kept if isinstance(entry, dict)}
        taken = kept_names | {tool.name for tool in tools}
        request = self._request(offered, kept_names, max_tools)
        answer = asyncio.run(self._llm.ask(RecipeDrafts, MULTI_STEP_INSTRUCTIONS, request))

        recipes = self._usable(answer.tools if answer is not None else [], offered, taken)[:max_tools]
        if not recipes:
            sys.exit(NO_MULTI_STEP_TOOLS)
        self._file.write_recipes([*kept, *recipes])

        return len(recipes)

    def _usable(self, drafts: list[RecipeDraft], offered: list[Tool], taken: set[str]) -> list[dict[str, Any]]:
        """
        Keep the drafts that can run, and warn about the others.

        :param drafts: The model's answer.
        :param offered: The tools the model was shown; a step may use no others.
        :param taken: Names that are already in use.
        :returns: The entries to save.
        """
        assembler = RecipeAssembler(offered)
        validator = RecipeValidator(offered)
        names = set(taken)
        recipes: list[dict[str, Any]] = []

        for draft in drafts:
            entry, problems = self._check(draft, assembler, validator, names)
            for problem in problems:
                logger.warning(problem)
            if not problems:
                names.add(draft.name)
                recipes.append(entry)

        return recipes

    def _check(
        self, draft: RecipeDraft, assembler: RecipeAssembler, validator: RecipeValidator, taken: set[str]
    ) -> tuple[dict[str, Any], list[str]]:
        """
        Turn a draft into an entry and check it.

        :param draft: The draft.
        :param assembler: Builds the entry.
        :param validator: Checks the entry.
        :param taken: Names that are already in use.
        :returns: The entry and one message per problem.
        """
        if len(draft.steps) < 2:
            return {}, [RECIPE_PROBLEM.format(name=draft.name, problem=RECIPE_TOO_SHORT)]
        try:
            entry = assembler.assemble(draft)
        except ValueError as error:
            return {}, [RECIPE_PROBLEM.format(name=draft.name, problem=error)]

        _, problems = validator.validate(entry, taken)

        return entry, problems

    def _request(self, offered: list[Tool], kept_names: set[str], max_tools: int) -> str:
        """
        Write the request to the model.

        :param offered: The tools it may use.
        :param kept_names: The multi-step tools there already are.
        :param max_tools: How many tools to ask for at most.
        :returns: The request text.
        """
        briefs = [self._brief(tool) for tool in offered]

        return MULTI_STEP_REQUEST.format(count=max_tools, tools="\n\n".join(briefs), names=", ".join(sorted(kept_names)) or NO_DESCRIPTION)

    def _brief(self, tool: Tool) -> str:
        """
        Describe a tool.

        :param tool: The tool.
        :returns: Its name, operation, description and schemas as text.
        """
        response = json.dumps(tool.response_schema) if tool.response_schema is not None else UNKNOWN_RESPONSE

        return MULTI_STEP_TOOL_BRIEF.format(
            name=tool.name,
            method=tool.method.upper(),
            path=tool.path,
            description=tool.description or NO_DESCRIPTION,
            schema=json.dumps(tool.input_schema),
            response=response,
        )
