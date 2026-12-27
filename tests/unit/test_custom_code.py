"""Bridge 8 creates empty CustomCode nodes and protects their script contents."""

from unittest.mock import Mock

import pytest
from pydantic import validate_call

from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import flow_build

FLOW = "測試流程"
ADD = "create_process_flow_activity"
DROP = "delete_process_flow_activity"
LINK = "connect_process_flow_activities"
UNLINK = "disconnect_process_flow_activities"
MOVE = "reconnect_process_flow_activities"
REPLY = {"model_id": "fixture:1"}
INPUT = {"id": 1, "type": "Delay", "name": "A", "edges": []}
CODE = {
    "id": 2,
    "type": "CustomCode",
    "name": "B",
    "x": 20,
    "y": 40,
    "code_empty": 1,
    "edges": [],
}
OUTPUT = {"id": 3, "type": "Sink", "name": "C", "edges": []}
CHAIN = [INPUT, CODE, OUTPUT]
PORT = {"kind": "port", "port": 1, "target": 2}
NEXT = {"kind": "next", "target": 3}


def page(items):
    return {
        **REPLY,
        "name": FLOW,
        "total": len(items),
        "items": items,
        "time": 0,
        "running": False,
    }


@pytest.fixture
def api():
    tools = {}
    client = Mock(explicit=True, version=8)
    client.before.return_value = "record"

    def tool(fn):
        tools[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)

    flow_build.register(tool, client)
    return client, tools


@pytest.mark.parametrize("version", [6, 7])
@pytest.mark.parametrize(
    "op,args",
    [
        (ADD, ("CustomCode", "B", 20, 40)),
        (DROP, (2, "B", True)),
        (LINK, (1, 2, "A", "B")),
        (LINK, (2, 3, "B", "C")),
        (UNLINK, (2, 3, "B", "C")),
        (MOVE, (1, 3, "A", "C", 2, "B")),
    ],
)
def test_no_custom_code_writes_on_legacy_bridge(api, version, op, args):
    client, tools = api
    client.version = version
    client.request.return_value = page(CHAIN)
    with pytest.raises(BridgeError, match="needs_new_bridge"):
        tools[op](FLOW, *args)
    client.before.assert_not_called()
    assert all(c.args == ("inspect_flows",) for c in client.request.call_args_list)


def test_create_blank_only(api):
    client, tools = api
    for kw in (
        {"source": "return 1;"},
        {"code": ""},
        {"delay": 2},
        {"decision_port": 1},
    ):
        with pytest.raises(ValueError):
            tools[ADD](FLOW, "CustomCode", "B", 20, 40, **kw)
    assert not client.method_calls
    client.request.side_effect = [page([INPUT]), REPLY, page([INPUT, CODE])]
    result = tools[ADD](FLOW, "CustomCode", "B", 20, 40)
    assert result["verified"] and result["node"] == CODE
    params = client.request.call_args_list[1].kwargs
    assert params["key"] == "CustomCode" and "source" not in params


@pytest.mark.parametrize("empty", [None, 0])
def test_fail_closed_if_script_present_or_unknown(api, empty):
    client, tools = api
    node = CODE.copy()
    if empty is None:
        node.pop("code_empty")
    else:
        node["code_empty"] = empty
    client.request.side_effect = [page([INPUT]), REPLY, page([INPUT, node])]
    with pytest.raises(BridgeError) as error:
        tools[ADD](FLOW, "CustomCode", "B", 20, 40)
    assert error.value.code == "verification_failed"
    assert error.value.details["history"] == "record"
    client.reset_mock()
    client.request.side_effect = [page([INPUT, node])]
    with pytest.raises(BridgeError, match="script_not_empty"):
        tools[DROP](FLOW, 2, "B", True)
    client.before.assert_not_called()


def test_delete_only_disconnected_empty_code(api):
    client, tools = api
    client.request.side_effect = [
        page([INPUT | {"edges": [PORT]}, CODE]),
        page(CHAIN),
        REPLY,
        page([INPUT, OUTPUT | {"id": 2}]),
    ]
    with pytest.raises(BridgeError, match="connected_activity"):
        tools[DROP](FLOW, 2, "B", True)
    client.before.assert_not_called()
    assert tools[DROP](FLOW, 2, "B", True)["removed"] == CODE


def test_wire_script_preserving_contents_and_single_output(api):
    client, tools = api
    node = CODE | {"code_empty": 0}
    linked = node | {"edges": [NEXT]}
    client.request.side_effect = [
        page([INPUT, node, OUTPUT]),
        REPLY,
        page([INPUT, linked, OUTPUT]),
        page([INPUT, linked, OUTPUT]),
        page([INPUT, linked, OUTPUT]),
        REPLY,
        page([INPUT, node, OUTPUT]),
    ]
    assert tools[LINK](FLOW, 2, 3, "B", "C")["source"] == linked
    with pytest.raises(BridgeError, match="already_connected"):
        tools[LINK](FLOW, 2, 1, "B", "A")
    assert tools[UNLINK](FLOW, 2, 3, "B", "C")["source"] == node
    assert client.before.call_count == 2


def test_reconnect_and_merge_into_custom_code(api):
    client, tools = api
    previous = INPUT | {"edges": [PORT | {"target": 3}]}
    joined = INPUT | {"edges": [PORT]}
    second = joined | {"id": 4, "name": "D"}
    client.request.side_effect = [
        page([previous, CODE, OUTPUT, second]),
        REPLY,
        page([joined, CODE, OUTPUT, second]),
    ]
    result = tools[MOVE](FLOW, 1, 3, "A", "C", 2, "B")
    assert result["target"] == CODE and result["previous_target"] == OUTPUT
    assert client.request.call_args_list[1].kwargs["new_target_inputs"] == 1
