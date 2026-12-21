import json
import logging
from dataclasses import dataclass
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.constants import (
    CALL_API_UNAVAILABLE,
    CALL_LIMIT_REACHED,
    DEFAULT_MAX_CALLS,
    INSTRUCTIONS,
    MAX_AGENT_TURNS,
    MAX_RESPONSE_CHARS,
    REMINDER,
    SUBMIT_REJECTED,
    SUBMIT_TOOL_NAME,
)
from auto_mcp.openapi.tools import Tool

logger = logging.getLogger("auto_mcp")

SUBMIT_TOOL: dict[str, Any] = {
    "name": SUBMIT_TOOL_NAME,
    "description": "Submit the final descriptions. Ends the task.",
    "parameters": {
        "type": "object",
        "properties": {
            "description": {"type": "string", "description": "What the tool does and when to use it."},
            "parameters": {"type": "object", "additionalProperties": {"type": "string"}, "description": "Parameter path -> description."},
        },
        "required": ["description"],
    },
}


@dataclass
class Run:
    """The state of the agent loop for one tool."""

    tool: Tool
    may_call: bool
    calls_left: int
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
        bound = self._model.bind_tools(self._offered_tools(tool, may_call))
        run = Run(tool, may_call, self._max_calls, [SystemMessage(INSTRUCTIONS), HumanMessage(self._brief(tool))])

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
            answer = await self._answer_call(run, requested["args"])

        if answer is not None:
            run.messages.append(ToolMessage(content=answer, tool_call_id=requested["id"]))

        return submission

    def _offered_tools(self, tool: Tool, may_call: bool) -> list[dict[str, Any]]:
        """
        Build the tool definitions the model may use.

        :param tool: The tool being described; its ``inputSchema`` is the schema of ``call_api``.
        :param may_call: Whether ``call_api`` is offered at all.
        :returns: ``submit``, plus ``call_api`` if allowed.
        """
        call_api = {"name": "call_api", "description": f"Call {tool.method.upper()} {tool.path} with these arguments.", "parameters": tool.input_schema}

        return [SUBMIT_TOOL, call_api] if may_call else [SUBMIT_TOOL]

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
        description = args.get("description")
        if not isinstance(description, str) or not description.strip():
            return None

        return {"description": description, "parameters": self._clean_parameters(args.get("parameters"))}

    def _clean_parameters(self, raw: Any) -> dict[str, str]:
        """
        Keep only usable parameter descriptions.

        :param raw: The ``parameters`` argument: an object, or JSON text of one, as some providers send it.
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

    async def _answer_call(self, run: Run, arguments: dict[str, Any]) -> str:
        """
        Run one ``call_api`` request of the model.

        :param run: The state of the loop; its call budget is used up by the request.
        :param arguments: Arguments chosen by the model.
        :returns: The text to show the model: the response, or the reason nothing was sent.
        """
        if not run.may_call:
            return CALL_API_UNAVAILABLE
        if run.calls_left <= 0:
            return CALL_LIMIT_REACHED
        run.calls_left -= 1

        problems = run.tool.validate_arguments(arguments)
        if problems:
            details = "\n".join(problems)
            return f"Invalid arguments:\n{details}"

        return await self._send(run.tool, arguments)

    async def _send(self, tool: Tool, arguments: dict[str, Any]) -> str:
        """
        Call the API and render the outcome for the model.

        :param tool: The tool whose operation is called.
        :param arguments: Validated arguments.
        :returns: The status and the truncated body, or the error text if the request failed.
        """
        try:
            response = await self._api_client.call(tool, arguments)
        except Exception as error:  # the model picks arbitrary arguments, so any failure must go back to it
            return f"API request failed: {error!r}"

        return f"HTTP {response.status_code}\n{response.text[:MAX_RESPONSE_CHARS]}"
