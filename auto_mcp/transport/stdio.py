import asyncio
import json
import sys

from auto_mcp.transport.streamable_http import Process


class StdioTransport:
    """MCP over stdin/stdout: one JSON-RPC message per line."""

    def __init__(self, process: Process) -> None:
        """
        :param process: Coroutine that handles one raw message and returns the response, if any.
        """
        self._process = process

    async def serve(self) -> None:
        """Read messages from stdin until it closes and write the responses to stdout."""
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        loop = asyncio.get_running_loop()

        while line := await loop.run_in_executor(None, sys.stdin.readline):
            response = await self._process(line)
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()
