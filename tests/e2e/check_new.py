"""Run from the project root after clicking New on a disposable start.bat session."""

import argparse
import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def verify(instance, generation):
    root = Path.cwd()
    server = StdioServerParameters(command=sys.executable, args=[str(root / "run.py")], cwd=root)
    async with stdio_client(server) as (r, w), ClientSession(r, w) as session:
        await session.initialize()

        async def call(name, **args):
            result = await session.call_tool("flexsim_" + name, args)
            envelope = result.structuredContent
            if not envelope or not envelope["ok"]:
                raise RuntimeError(envelope or result.content)
            return envelope["data"]

        status = await call("connect", instance_id=instance)
        print({k: status[k] for k in ("pid", "generation", "time", "unit", "path", "running")})
        if status["path"] or status["time"] or status["running"]:
            raise RuntimeError("This is not an empty, new, stopped model.")
        if (
            not isinstance(status["unit"], str)
            or not status["unit"]
            or status["generation"] <= generation
        ):
            raise RuntimeError("New has not completed. Check the native units dialog and 3D view.")
        assert not (await call("list_objects"))["total"]
        print("PASS: New was initialized and MCP sees an empty model.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("instance")
    parser.add_argument("--previous-generation", type=int, default=1)
    args = parser.parse_args()
    asyncio.run(verify(args.instance, args.previous_generation))
