"""Use only after the 10/15/12 line acceptance test, with an explicit test instance and file."""

import argparse
import asyncio
import sys
from pathlib import Path
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[2]


async def check(session, identifier, model):
    async def call(tool, **args):
        out = await session.call_tool("flexsim_" + tool, args)
        result = out.structuredContent or {}
        if out.isError or not result.get("ok"):
            raise RuntimeError(tool, result.get("error", out.content))
        print(tool, result["operation_id"], flush=True)
        return result["data"]

    state = await call("connect", instance_id=identifier)
    assert Path(state["path"]) == model and (
        model.name.startswith("MCP_")
        or (
            model.name.startswith("backup_")
            and model.parent.name == identifier
            and model.parent.parent.name == "sessions"
        )
    )
    assert state["bridge_version"] >= 2 and not state["running"] and state["time"] == 28800
    rows = (await call("list_objects"))["objects"]
    assert [r["name"] for r in rows] == [
        "Source1",
        "Queue1",
        "Processor1",
        "Processor2",
        "Processor3",
        "Sink1",
    ]
    assert [r["properties"]["ProcessTime"] for r in rows[2:5]] == [10, 15, 12]
    assert (await call("get_throughput"))["total_input"] == 1918
    assert (await call("reconnect", instance_id=identifier))["model_id"] == state["model_id"]
    assert (await call("get_capabilities"))["global_tables"]
    assert (await call("get_model_tree", offset=2, limit=1))["objects"][0]["name"] == "Processor1"
    assert (await call("get_model_summary"))["connections_in_page"] == 5
    assert (await call("find_object", name="Queue1"))["type"] == "Queue"
    assert (await call("list_ports", name="Queue1"))["outputs"] == [[1, "Processor1", 1]]
    assert (await call("list_properties", name="Processor1"))["SetupTime"] == 0
    assert (await call("get_labels", name="Processor2"))["labels"] == {}
    assert (await call("get_script", name="Processor1", property_name="SendToPort"))["source"]
    print("export", await call("export_statistics"))
    print("diagnostic", await call("get_errors", limit=1))
    print("compiler", await call("check_model_flexscript"))
    name = "工單 " + uuid4().hex[:5]
    print("table", name, flush=True)
    await call("create_table", name=name, rows=2, cols=2)
    assert name in (await call("list_tables"))["tables"]
    values = [["鑽孔", 15.5], ["裝配", 20]]
    await call(
        "write_table", name=name, values=values, row_headers=["一", "二"], column_headers=["工序", "秒"]
    )
    print("data", await call("get_table", name=name))
    exported = await call("export_csv", name=name)
    await call("set_table_cell", name=name, row=1, col=2, value=18)
    assert (await call("get_table_cell", name=name, row=1, col=2))["value"] == 18
    await call("import_csv", name=name, filename=exported["filename"])
    table = await call("get_table", name=name)
    assert table["values"] == values and table["column_headers"] == ["工序", "秒"]
    print("csv", exported)
    saved = await call("save_model_as_copy", confirm_change_active_path=True)
    assert Path(saved["active_path"]) == Path(saved["file"]) != model
    print("backup", saved, flush=True)
    assert (await call("connect", instance_id=identifier))["generation"] > state["generation"]
    assert (await call("get_table", name=name))["values"] == values
    print("PASS extras")


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance-id", required=True)
    parser.add_argument("--model", required=True, type=Path)
    args = parser.parse_args()
    server = StdioServerParameters(command=sys.executable, args=[str(ROOT / "run.py")], cwd=ROOT)
    async with stdio_client(server) as (r, w), ClientSession(r, w) as session:
        await session.initialize()
        await check(session, args.instance_id, args.model.resolve(strict=True))


if __name__ == "__main__":
    asyncio.run(main())
