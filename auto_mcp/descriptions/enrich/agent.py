import json
import logging
from dataclasses import dataclass
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from pydantic import ValidationError

from auto_mcp.constants import DEFAULT_MAX_CALLS, INSTRUCTIONS, MAX_AGENT_TURNS, REMINDER, SUBMIT_REJECTED, SUBMIT_TOOL_NAME
from auto_mcp.descriptions.enrich.api_call import ApiCallTool
from auto_mcp.descriptions.enrich.submission import Submission
from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import Tool

logger = logging.getLogger("auto_mcp")


@dataclass
class Run:
    """The state of the agent loop for one tool."""

    api_call: ApiCallTool
    messages: list[BaseMessage]


class Enricher:
    """Lets a chat model study one tool, optionally by calling the real API, and write its descriptions."""

    def __init__(self, model: BaseChatModel, api_client: ApiClient, max_calls: int = DEFAULT_MAX_CALLS) -> None:
        """
        :param model: A LangChain chat model that supports tool calling.
        :param api_client: Client used to run the API calls the model asks for.
        :param max_calls: How many API calls the model may make per tool.
        """
        self._model = model
        self._api_client = api_client
        self._max_calls = max_calls

    async def enrich(self, tool: Tool, may_call: bool) -> dict[str, Any] | None:
        """
        Run the agent loop for one tool.

        :param tool: The tool to describe.
        :param may_call: Whether the model may call the tool's API operation.
        :returns: ``{"description": str, "parameters": {path: str}}``, or ``None`` if the model never submitted.
        """
        api_call = ApiCallTool(tool, self._api_client, may_call, self._max_calls)
        bound = self._model.bind_tools(self._offered_tools(api_call))
        run = Run(api_call, [SystemMessage(INSTRUCTIONS), HumanMessage(self._brief(tool))])

        turns = range(MAX_AGENT_TURNS)

        for _ in turns:
            reply: AIMessage = await bound.ainvoke(run.messages)
            run.messages.append(reply)

            submission = await self._handle_reply(run, reply)
            if submission is not None:
                return submission

        logger.warning("Model did not submit descriptions for %s", tool.name)

        return None

    async def _handle_reply(self, run: Run, reply: AIMessage) -> dict[str, Any] | None:
        """
        React to one model reply: answer its tool calls, or remind it to submit.

        :param run: The state of the loop; its messages receive the answers.
        :param reply: The model's reply.
        :returns: The accepted submission, or ``None`` if the loop goes on.
        """
        if not reply.tool_calls:
            run.messages.append(HumanMessage(REMINDER))
            return None

        for requested in reply.tool_calls:
            submission = await self._handle_request(run, requested)
            if submission is not None:
                return submission

        return None

    async def _handle_request(self, run: Run, requested: dict[str, Any]) -> dict[str, Any] | None:
        """
        Run one tool call of the model and put the answer into the conversation.

        :param run: The state of the loop.
        :param requested: The tool call: ``name``, ``args`` and ``id``.
        :returns: The accepted submission if this was a valid ``submit``, otherwise ``None``.
        """
        if requested["name"] == SUBMIT_TOOL_NAME:
            submission = self._parse_submission(requested["args"])
            answer = None if submission is not None else SUBMIT_REJECTED
        else:
            submission = None
            answer = await run.api_call.answer(requested["args"])

        if answer is not None:
            run.messages.append(ToolMessage(content=answer, tool_call_id=requested["id"]))

        return submission

    def _offered_tools(self, api_call: ApiCallTool) -> list[dict[str, Any]]:
        """
        Build the tool definitions the model may use.

        :param api_call: The ``call_api`` tool of this run.
        :returns: ``submit``, plus ``call_api`` if allowed.
        """
        submit = Submission.tool_definition()

        return [submit, api_call.definition()] if api_call.allowed else [submit]

    def _brief(self, tool: Tool) -> str:
        """
        Describe the tool to the model.

        :param tool: The tool being described.
        :returns: Its name, operation, current description and input schema as text.
        """
        return (
            f"Tool: {tool.name}\nOperation: {tool.method.upper()} {tool.path}\n"
            f"Current description: {tool.description or '(none)'}\nInput schema: {json.dumps(tool.input_schema)}"
        )

    def _parse_submission(self, args: dict[str, Any]) -> dict[str, Any] | None:
        """
        Check and normalise the arguments of ``submit``.

        :param args: What the model passed to ``submit``.
        :returns: ``{"description": str, "parameters": {path: str}}``, or ``None`` if the description is missing or blank.
        """
        try:
            submission = Submission.model_validate(args)
        except ValidationError:
            return None

        return submission.model_dump()
