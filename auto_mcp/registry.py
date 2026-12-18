from typing import Any

from auto_mcp.errors import METHOD_NOT_FOUND, build_error
from auto_mcp.lifecycle_meta import Lifecycle


class Registry:
    """The only place where all the steps are gathered: ``method`` -> step class."""

    def __init__(self) -> None:
        self._steps: dict[str, type[Lifecycle]] = {}

    def register(self, step: type[Lifecycle]) -> type[Lifecycle]:
        """
        Decorator: add a step class to the registry based on its ``method``.

        :param step: A step class with the ``method`` attribute set.
        :returns: The same class, unchanged.
        """
        self._steps[step.method] = step
        return step

    async def handle(self, request: dict[str, Any]) -> dict[str, Any]:
        """
        Find the step for the ``method`` request and return its response.

        :param request: A request from the client.
        :returns: The JSON-RPC response.
        """
        method = request["method"]
        step = self._steps.get(method)
        if step is None:
            return build_error(request["id"], METHOD_NOT_FOUND, f"Method not found: {method}")
        return await step(request).to_dict()


registry = Registry()
