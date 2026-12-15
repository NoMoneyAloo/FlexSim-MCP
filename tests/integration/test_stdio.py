import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_real_stdio_and_schema():
    async def exercise():
        root = Path(__file__).resolve().parents[2]
        params = StdioServerParameters(command=sys.executable, args=[str(root / "run.py")], cwd=root)
        async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            assert len(tools) == 61 and all(
                t.inputSchema and t.outputSchema and t.description for t in tools
            )
            assert not any("execute" in t.name for t in tools)
            annotations = {t.name: t.annotations for t in tools}
            assert annotations["flexsim_get_time"].readOnlyHint
            assert not annotations["flexsim_set_property"].readOnlyHint
            assert annotations["flexsim_save_model_as_copy"].destructiveHint
            assert annotations["flexsim_reset"].openWorldHint
            result = await client.call_tool("flexsim_get_version", {})
            assert result.structuredContent["data"]["version"].startswith("27.")
            stale = await client.call_tool("flexsim_connect", {"instance_id": "missing"})
            assert stale.structuredContent["error"]["code"] == "no_bridge"
            refused = await client.call_tool("flexsim_reset", {})
            assert refused.structuredContent["error"]["code"] == "connect_required"
            invalid = await client.call_tool(
                "flexsim_create_object", {"object_type": "NoClass", "name": "測試"}
            )
            assert invalid.isError
            again = await client.call_tool("flexsim_get_capabilities", {})
            assert again.structuredContent["ok"]

    asyncio.run(exercise())
