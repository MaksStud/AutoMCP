from collections.abc import Iterable
from typing import Any

from auto_mcp.protocol.context import ServerContext
from auto_mcp.constants import INVALID_PARAMS, METHOD_NOT_FOUND, METHOD_NOT_FOUND_MESSAGE
from auto_mcp.protocol.errors import InvalidParamsError, JsonRpcError
from auto_mcp.protocol.step import Lifecycle


class Registry:
    """The only place where all the steps are gathered: ``method`` -> step class."""

    def __init__(self, steps: Iterable[type[Lifecycle]]) -> None:
        """
        :param steps: The step classes to serve, each with its ``method`` attribute set.
        """
        self._steps: dict[str, type[Lifecycle]] = {step.method: step for step in steps}

    async def handle(self, request: dict[str, Any], context: ServerContext) -> dict[str, Any]:
        """
        Find the step for the ``method`` request and return its response.

        :param request: A request from the client.
        :param context: The server the request is addressed to.
        :returns: The JSON-RPC response.
        """
        method = request["method"]
        step = self._steps.get(method)
        if step is None:
            return JsonRpcError(METHOD_NOT_FOUND, METHOD_NOT_FOUND_MESSAGE.format(method=method)).response(request["id"])

        try:
            return await step(request, context).to_dict()
        except InvalidParamsError as error:
            return JsonRpcError(INVALID_PARAMS, str(error)).response(request["id"])
