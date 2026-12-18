import asyncio
import json
import sys

from auto_mcp.transport.streamable_http import Process


async def serve_stdio(process: Process) -> None:
    """
    Read JSON-RPC messages line by line from stdin and write the responses to stdout.

    :param process: Coroutine that handles one raw message and returns the response, if any.
    """
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    loop = asyncio.get_running_loop()

    while line := await loop.run_in_executor(None, sys.stdin.readline):
        response = await process(line)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
