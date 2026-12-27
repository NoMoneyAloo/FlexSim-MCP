import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_real_stdio_and_schema():
    async def exercise():
        root = Path(__file__).resolve().parents[2]
        params = StdioServerParameters(
            command=sys.executable, args=[str(root / "run.py")], cwd=root
        )
        async with (
            stdio_client(params) as (read, write),
            ClientSession(read, write) as client,
        ):
            await client.initialize()
            tools = (await client.list_tools()).tools
            assert len(tools) == 109 and all(
                t.inputSchema and t.outputSchema and t.description for t in tools
            )
            assert not any("execute" in t.name for t in tools)
            add = "flexsim_create_process_flow_activity"
            schema = next(t.inputSchema for t in tools if t.name == add)
            props = schema["properties"]
            assert "AssignLabels" in props["activity_type"]["enum"]
            for name, value in (
                ("label_name", "label_value"),
                ("decision_label", "decision_value"),
            ):
                label = props[name]["anyOf"][0]
                assert label["pattern"] == "^[A-Za-z_][A-Za-z0-9_]{0,63}$"
                assert props[value]["anyOf"][0]["type"] == "number"
                assert {name, value}.isdisjoint(schema["required"])
            annotations = {t.name: t.annotations for t in tools}
            for name in (
                "get_geometry",
                "get_layout",
                "get_storage_contents",
                "list_model_parameters",
                "get_model_parameter",
                "list_groups",
                "get_group",
                "list_lists",
                "get_list",
                "list_process_flows",
                "get_process_flow",
                "list_scripts",
                "get_script",
            ):
                hints = annotations["flexsim_" + name]
                assert hints.readOnlyHint and hints.idempotentHint
                assert not hints.destructiveHint and not hints.openWorldHint
            for action in (
                "create_process_flow",
                "preview_script",
                "set_script",
                "restore_script",
                "delete_process_flow",
                "delete_process_flow_activity",
                "disconnect_process_flow_activities",
                "reconnect_process_flow_activities",
                "create_process_flow_activity",
                "connect_process_flow_activities",
                "create_global_list",
                "rename_global_list",
                "rename_group",
                "set_model_parameter",
                "create_group",
                "add_group_member",
                "remove_group_member",
                "push_list_entry",
                "remove_list_entry",
                "rename_process_flow",
                "rename_process_flow_node",
                "set_process_flow_delay",
                "swap_process_flow_outputs",
            ):
                hints = annotations["flexsim_" + action]
                assert not hints.readOnlyHint and not hints.idempotentHint
            for action in (
                "delete_process_flow",
                "delete_process_flow_activity",
                "disconnect_process_flow_activities",
                "reconnect_process_flow_activities",
            ):
                assert annotations["flexsim_" + action].destructiveHint
            for action in ("set_script", "restore_script"):
                assert annotations["flexsim_" + action].destructiveHint
                assert annotations["flexsim_" + action].openWorldHint
            assert annotations["flexsim_get_time"].readOnlyHint
            assert not annotations["flexsim_set_property"].readOnlyHint
            assert annotations["flexsim_save_model_as_copy"].destructiveHint
            assert annotations["flexsim_reset"].openWorldHint
            result = await client.call_tool("flexsim_get_version", {})
            assert result.structuredContent["data"]["version"].startswith("27.")
            stale = await client.call_tool(
                "flexsim_connect", {"instance_id": "missing"}
            )
            assert stale.structuredContent["error"]["code"] == "no_bridge"
            refused = await client.call_tool("flexsim_reset", {})
            assert refused.structuredContent["error"]["code"] == "connect_required"
            args = {
                "name": "測試流程",
                "activity_type": "AssignLabels",
                "activity_name": "註記",
                "x": 0,
                "y": 0,
                "label_name": "Workstation_1",
                "label_value": -2.5,
            }
            for invalid_label in ({"label_value": "2"}, {"label_name": "ID"}):
                invalid = await client.call_tool(add, args | invalid_label)
                assert invalid.isError
            unbound = await client.call_tool(add, args)
            assert unbound.structuredContent["error"]["code"] == "connect_required"
            decision = {
                "name": "測試流程",
                "activity_type": "Decide",
                "activity_name": "分流",
                "x": 0,
                "y": 60,
                "decision_label": "Workstation_1",
                "decision_value": 0,
            }
            unbound = await client.call_tool(add, decision)
            assert unbound.structuredContent["error"]["code"] == "connect_required"
            invalid = await client.call_tool(add, decision | {"decision_value": False})
            assert invalid.isError
            invalid = await client.call_tool(
                "flexsim_create_object", {"object_type": "NoClass", "name": "測試"}
            )
            assert invalid.isError
            again = await client.call_tool("flexsim_get_capabilities", {})
            assert again.structuredContent["ok"]
            assert again.structuredContent["data"]["flow_assign_labels"] is False
            assert again.structuredContent["data"]["flow_label_decision"] is False

    asyncio.run(exercise())
