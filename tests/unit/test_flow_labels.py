"""Only Bridge 9's single, literal, managed Token label may participate in edits."""

from unittest.mock import Mock, call

import pytest
from pydantic import validate_call

from flexsim_mcp import client as adapter
from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import flow_build, flow_edit, inspection

FLOW = "加工"
ADD = "create_process_flow_activity"
DROP = "delete_process_flow_activity"
LINK = "connect_process_flow_activities"
UNLINK = "disconnect_process_flow_activities"
MOVE = "reconnect_process_flow_activities"
RENAME = "rename_process_flow_node"
READ = "inspect_flows"
REPLY = {"model_id": "fixture:1"}
BEFORE = {"id": 1, "type": "Delay", "name": "A", "edges": []}
PAIR = {"label_name": "Job_7", "label_value": -2.5}
RULE = {"decision_label": "Job_7", "decision_value": 0}
BRANCH = {
    "id": 1,
    "type": "Decide",
    "name": "D",
    "x": 0,
    "y": 10,
    "decision_port": 1,
    **RULE,
    "edges": [],
}
ASSIGN = {
    "id": 2,
    "type": "AssignLabels",
    "name": "B",
    "x": 30,
    "y": 40,
    "label_managed": 1,
    **PAIR,
    "edges": [],
}
SINK = {"id": 3, "type": "Sink", "name": "C", "edges": []}
CHAIN = [BEFORE, ASSIGN, SINK]
PORT = {"kind": "port", "port": 1, "target": 2}
NEXT = {"kind": "next", "target": 3}


def page(nodes, **changes):
    return {
        **REPLY,
        "name": FLOW,
        "total": len(nodes),
        "items": nodes,
        "time": 0,
        "running": False,
        **changes,
    }


@pytest.fixture
def api():
    tools = {}
    client = Mock(explicit=True, version=9)
    client.before.return_value = "record"

    def tool(fn):
        tools[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)

    for module in (flow_build, flow_edit, inspection):
        module.register(tool, client)
    return client, tools


def test_reject_invalid_label_configuration_before_read(api):
    client, tools = api
    add = tools[ADD]
    for bad in (
        {},
        {"label_name": "Cost"},
        {"label_value": 0},
        PAIR | {"delay": 1},
        PAIR | {"inter_arrival_time": 2},
        PAIR | {"arrival_at_time_zero": False},
        PAIR | {"decision_port": 2},
        PAIR | {"decision_time": 2},
    ):
        with pytest.raises(ValueError):
            add(FLOW, "AssignLabels", "B", 30, 40, **bad)
    for bad in (True, None, "0", "return 5;", float("inf"), float("nan"), -1e13, 1e13):
        with pytest.raises(ValueError):
            add(FLOW, "AssignLabels", "B", 30, 40, label_name="cost", label_value=bad)
    reserved = (
        "activity childRank children entryTime ID instance labels labelProperties parent "
        "processFlow Name stopCount color release setColor setShape stop resume byID create"
    )
    for bad in (
        "",
        "商品",
        "9x",
        "A ",
        "a.b",
        'x";',
        "a\n",
        "x" * 65,
        *reserved.split(),
    ):
        with pytest.raises(ValueError):
            add(FLOW, "AssignLabels", "B", 30, 40, label_name=bad, label_value=0)
    for kind in ("Delay", "Sink", "CustomCode", "Decide", "InterArrivalSource"):
        with pytest.raises(ValueError):
            add(FLOW, kind, "B", 30, 40, **PAIR)
    assert not client.method_calls


def test_decide_condition_is_typed_exclusive_and_only_on_bridge_9(api):
    client, tools = api
    for bad in (
        {"decision_label": "Job_7"},
        {"decision_value": 0},
        RULE | {"decision_time": 1},
        RULE | {"decision_label": "children"},
        RULE | {"decision_label": 'route";'},
        RULE | {"decision_value": "0"},
        RULE | {"decision_value": float("nan")},
        RULE | {"decision_value": 1e13},
        RULE | {"decision_value": False},
        RULE | PAIR,
    ):
        with pytest.raises(ValueError):
            tools[ADD](FLOW, "Decide", "D", 0, 10, **bad)
    with pytest.raises(ValueError):
        tools[ADD](FLOW, "AssignLabels", "B", 0, 10, **PAIR, **RULE)
    client.version = 8
    with pytest.raises(BridgeError, match="needs_new_bridge"):
        tools[ADD](FLOW, "Decide", "D", 0, 10, **RULE)
    assert not client.method_calls


@pytest.mark.parametrize("port,value", [(1, 0), (2, -2.5)])
def test_create_decide_by_label_reads_exact_pair_and_matching_output(api, port, value):
    client, tools = api
    kwargs = RULE | {"decision_value": value}
    if port == 2:
        kwargs["decision_port"] = port
    node = BRANCH | kwargs
    client.request.side_effect = [page([]), REPLY, page([node])]
    result = tools[ADD](FLOW, "Decide", "D", 0, 10, **kwargs)
    assert result["verified"] and result["node"] == node
    request = client.request.call_args_list[1].kwargs
    assert request["decision_port"] == port
    assert request["decision_label"] == "Job_7" and request["decision_value"] == value
    assert not {"decision_time", "source", "label_value", "label_name"} & request.keys()


@pytest.mark.parametrize(
    "changed",
    [
        {"decision_label": "job_7"},
        {"decision_value": 1},
        {"decision_value": None},
        {"decision_value": False},
        {"decision_time": 2},
        {"decision_port": 2},
    ],
)
def test_decide_rejects_partial_or_mixed_rule_after_request(api, changed):
    client, tools = api
    client.request.side_effect = [page([]), REPLY, page([BRANCH | changed])]
    with pytest.raises(BridgeError) as exc:
        tools[ADD](FLOW, "Decide", "D", 0, 10, **RULE)
    assert exc.value.code == "verification_failed"
    assert exc.value.details["inspect_before_retry"]
    assert [req.args[0] for req in client.request.call_args_list] == [READ, ADD, READ]


@pytest.mark.parametrize("value", [-1e12, -2.5, 0, 1e12])
def test_create_sends_only_literal_assignment_and_checks_readback(api, value):
    client, tools = api
    pair = {"label_name": "_" + "x" * 63, "label_value": value}
    created = ASSIGN | pair
    client.request.side_effect = [page([BEFORE]), REPLY, page([BEFORE, created])]
    result = tools[ADD](FLOW, "AssignLabels", "B", 30, 40, **pair)
    assert result["verified"] and result["node"] == created
    params = client.request.call_args_list[1].kwargs
    assert params == {
        "name": FLOW,
        "node_count": 1,
        "key": "AssignLabels",
        "other": "B",
        "x": 30,
        "y": 40,
        "delay": 0,
        "inter_arrival_time": 0,
        "arrival_at_time_zero": 1,
        **pair,
    }
    assert client.before.call_args.args[1]["nodes"] == [BEFORE]
    assert client.request.call_args == call(READ, name=FLOW, offset=0, limit=100)


@pytest.mark.parametrize(
    "after",
    [
        page([BEFORE, ASSIGN | {"label_managed": 0}]),
        page([BEFORE, ASSIGN | {"label_name": "job_7"}]),
        page([BEFORE, ASSIGN | {"label_value": 2.5}]),
        page([BEFORE, ASSIGN], model_id="fixture:2"),
        BridgeError("timeout"),
    ],
)
def test_failed_create_readback_reports_history_and_never_retries(api, after):
    client, tools = api
    client.request.side_effect = [page([BEFORE]), REPLY, after]
    with pytest.raises(BridgeError) as exc:
        tools[ADD](FLOW, "AssignLabels", "B", 30, 40, **PAIR)
    assert exc.value.code in ("verification_failed", "timeout")
    assert exc.value.details["history"] == "record"
    assert exc.value.details["inspect_before_retry"]
    assert [req.args[0] for req in client.request.call_args_list] == [READ, ADD, READ]


def test_old_bridge_and_duplicate_requests_cannot_create(api):
    client, tools = api
    client.version = 8
    with pytest.raises(BridgeError, match="needs_new_bridge"):
        tools[ADD](FLOW, "AssignLabels", "B", 30, 40, **PAIR)
    assert not client.method_calls
    client.version = 9
    client.request.return_value = page(CHAIN)
    with pytest.raises(BridgeError, match="duplicate_name"):
        tools[ADD](FLOW, "AssignLabels", "B", 30, 40, **PAIR)
    client.before.assert_not_called()


def test_transport_never_downgrades_a_label_rule_to_a_fixed_port(monkeypatch):
    client = adapter.Client()
    client.info = {"instance_id": "test"}
    client.version = 8
    client.explicit = True
    send = Mock(
        return_value={
            "session": "test",
            "generation": 1,
            "path": "",
            "running": 0,
            "time": 0,
        }
    )
    monkeypatch.setattr(adapter, "exchange", send)
    for action, params in (
        (ADD, {"key": "Decide", "decision_port": 1, **RULE}),
        (ADD, {"key": "AssignLabels", **PAIR}),
        (DROP, {"node_type": "AssignLabels"}),
        (LINK, {"target_type": "AssignLabels"}),
        (MOVE, {"new_target_type": "AssignLabels"}),
        (RENAME, {"node_type": "AssignLabels"}),
    ):
        with pytest.raises(BridgeError) as error:
            client.request(action, **params)
        assert error.value.code == "needs_new_bridge"
    send.assert_not_called()
    client.request(ADD, key="Decide", decision_port=1)
    send.assert_called_once()


@pytest.mark.parametrize(
    "op,args",
    [
        (DROP, (2, "B", True)),
        (RENAME, (2, "B", "新名稱")),
        (LINK, (1, 2, "A", "B")),
        (LINK, (2, 3, "B", "C")),
        (UNLINK, (2, 3, "B", "C")),
        (MOVE, (1, 3, "A", "C", 2, "B")),
    ],
)
def test_refuse_old_bridge_or_complex_assignments_at_either_endpoint(api, op, args):
    client, tools = api
    unknown = {k: v for k, v in ASSIGN.items() if k != "label_managed"}
    for version, node, error in (
        (8, ASSIGN, "needs_new_bridge"),
        (9, ASSIGN | {"label_managed": 0}, "unsupported_activity"),
        (9, ASSIGN | {"label_value": True}, "unsupported_activity"),
        (9, ASSIGN | {"label_name": "id"}, "unsupported_activity"),
        (9, unknown, "unsupported_activity"),
    ):
        client.version = version
        items = [node] if op == RENAME else [BEFORE, node, SINK]
        client.request.return_value = page(items, total=3)
        with pytest.raises(BridgeError, match=error):
            tools[op](FLOW, *args)
    client.before.assert_not_called()
    assert all(req.args == (READ,) for req in client.request.call_args_list)


def test_read_unmanaged_metadata_and_managed_pair_without_editing(api):
    client, tools = api
    unsupported = {"type": "AssignLabels", "id": 1, "label_managed": 0, "edges": []}
    nodes = [unsupported, ASSIGN]
    client.request.return_value = page(nodes, running=True, time=5)
    assert tools["get_process_flow"](FLOW)["nodes"] == nodes
    client.request.assert_called_once_with(READ, offset=0, limit=50, name=FLOW)
    client.before.assert_not_called()


def test_connect_retarget_merge_and_disconnect_preserve_label(api):
    client, tools = api
    from_a = BEFORE | {"edges": [PORT | {"target": 3}]}
    to_b = BEFORE | {"edges": [PORT]}
    extra = to_b | {"id": 4, "name": "D"}
    linked = ASSIGN | {"edges": [NEXT]}
    graph = [to_b, ASSIGN, SINK, extra]
    stack = [to_b, linked, SINK, extra]
    client.request.side_effect = [
        page([from_a, ASSIGN, SINK, extra]),
        REPLY,
        page(graph),
        page(graph),
        REPLY,
        page(stack),
        page(stack),
        page(stack),
        REPLY,
        page(graph),
    ]
    moved = tools[MOVE](FLOW, 1, 3, "A", "C", 2, "B")
    assert moved["target"] == ASSIGN and moved["previous_target"] == SINK
    assert client.request.call_args_list[1].kwargs["new_target_inputs"] == 1
    assert tools[LINK](FLOW, 2, 3, "B", "C")["source"] == linked
    with pytest.raises(BridgeError, match="already_connected"):
        tools[LINK](FLOW, 2, 1, "B", "A")
    assert tools[UNLINK](FLOW, 2, 3, "B", "C")["source"] == ASSIGN
    assert client.before.call_count == 3


def test_delete_requires_confirmation_disconnection_and_same_assignment(api):
    client, tools = api
    client.request.side_effect = [
        page([BEFORE | {"edges": [PORT]}, ASSIGN, SINK]),
        page(CHAIN),
        REPLY,
        page([BEFORE, SINK | {"id": 2}]),
    ]
    with pytest.raises(BridgeError, match="confirmation_required"):
        tools[DROP](FLOW, 2, "B", False)
    with pytest.raises(BridgeError, match="connected_activity"):
        tools[DROP](FLOW, 2, "B", True)
    client.before.assert_not_called()
    assert tools[DROP](FLOW, 2, "B", True)["removed"] == ASSIGN
    assert client.request.call_args_list[2].kwargs == {
        "name": FLOW,
        "node_count": 3,
        "key": "B",
        "node_id": 2,
        "confirmed": 1,
        "node_type": "AssignLabels",
        **PAIR,
    }
