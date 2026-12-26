"""Check Process Flow preconditions, exact write requests and independent readback."""

from unittest.mock import Mock, call

import pytest
from pydantic import ValidationError, validate_call

from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import flow_edit

FLOW = "出貨"
RENAME = "rename_process_flow"
NODE = "rename_process_flow_node"
DELAY = "set_process_flow_delay"
SWAP = "swap_process_flow_outputs"
REPLY = {"model_id": "fixture:1"}
WAIT = {
    "id": 2,
    "name": "等待",
    "type": "Delay",
    "delay_kind": "constant",
    "delay": 5,
    "edges": [{"kind": "next", "target": 3}],
}


def decision(a, b):
    return {
        "id": 3,
        "name": "分派",
        "type": "Decide",
        "edges": [
            {"kind": "port", "port": 1, "target": a},
            {"kind": "port", "port": 2, "target": b},
        ],
    }


def page(node=None, **changes):
    return {
        **REPLY,
        "name": FLOW,
        "items": [] if node is None else [node],
        "total": 5,
        "running": False,
        "time": 0,
        **changes,
    }


@pytest.fixture
def api():
    client = Mock(explicit=True, version=5)
    client.before.return_value = "history.json"
    tools = {}

    def tool(fn):
        tools[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)

    flow_edit.register(tool, client)
    return client, tools


@pytest.mark.parametrize(
    "op,args,before,after,write",
    [
        (RENAME, ("新流程",), None, None, {"other": "新流程"}),
        (NODE, (2, "等待", "揀貨"), WAIT, WAIT | {"name": "揀貨"}, {"other": "揀貨"}),
        (
            DELAY,
            (2, "等待", 5, 0.5),
            WAIT,
            WAIT | {"delay": 0.5},
            {"expected_delay": 5, "delay": 0.5},
        ),
        (
            SWAP,
            (3, "分派", 5, 4),
            decision(5, 4),
            decision(4, 5),
            {"first_target": 5, "second_target": 4},
        ),
    ],
)
def test_edit_records_previous_and_reads_exact_destination(
    api, op, args, before, after, write
):
    client, tools = api
    destination = "新流程" if op == RENAME else FLOW
    count = 0 if before is None else 5
    offset = before["id"] - 1 if before else 0
    client.request.side_effect = [
        page(before, total=count),
        REPLY,
        page(after, total=count, name=destination),
    ]
    result = tools[op](FLOW, *args)
    if before:
        write = write | {
            "node_type": before["type"],
            "key": before["name"],
            "node_id": before["id"],
        }
    assert client.method_calls == [
        call.request("inspect_flows", name=FLOW, offset=offset, limit=1),
        call.before(op, {"name": FLOW, "node": before, "requested": write}),
        call.request(op, name=FLOW, node_count=count, **write),
        call.request("inspect_flows", name=destination, offset=offset, limit=1),
    ]
    assert result["node"] == after and result["verified"] is True
    assert result["name"] == destination and result["previous_name"] == FLOW
    assert result["history"] == "history.json"


@pytest.mark.parametrize(
    "field,value,code",
    [("explicit", False, "connect_required"), ("version", 4, "needs_new_bridge")],
)
def test_rejects_before_read(api, field, value, code):
    client, tools = api
    setattr(client, field, value)
    with pytest.raises(BridgeError) as exc:
        tools[RENAME](FLOW, "新流程")
    assert exc.value.code == code
    assert not client.method_calls


@pytest.mark.parametrize(
    "op,args,read,code",
    [
        (RENAME, ("新流程",), page(running=True), "simulation_running"),
        (NODE, (2, "等待", "揀貨"), page(WAIT, time=3), "reset_required"),
        (NODE, (6, "等待", "揀貨"), page(), "not_found"),
        (NODE, (2, "舊名稱", "揀貨"), page(WAIT), "flow_changed"),
        (
            NODE,
            (2, "等待", "揀貨"),
            page(WAIT | {"type": "DisplayBlock"}),
            "unsupported_activity",
        ),
        (DELAY, (2, "等待", 4, 1), page(WAIT), "flow_changed"),
        (
            DELAY,
            (2, "等待", 5, 1),
            page(WAIT | {"delay_kind": "expression"}),
            "unsupported_delay",
        ),
        (SWAP, (3, "分派", 4, 5), page(decision(5, 4)), "flow_changed"),
        (SWAP, (3, "分派", 4, 4), page(decision(4, 4)), "unsupported_outputs"),
        (
            SWAP,
            (3, "分派", 4, 5),
            page(decision(4, 5) | {"edges": []}),
            "unsupported_outputs",
        ),
    ],
)
def test_invalid_state_or_stale_nodes_prevent_write(api, op, args, read, code):
    client, tools = api
    client.request.return_value = read
    with pytest.raises(BridgeError) as exc:
        tools[op](FLOW, *args)
    assert exc.value.code == code
    client.before.assert_not_called()
    assert client.request.call_count == 1
    assert client.request.call_args.args == ("inspect_flows",)


@pytest.mark.parametrize("delay", [-1, 1e13, float("nan"), True, "uniform(0,1)"])
def test_rejects_expressions_and_invalid_numbers_before_ipc(api, delay):
    client, tools = api
    with pytest.raises(ValidationError):
        tools[DELAY](FLOW, 2, "等待", 5, delay)
    assert not client.method_calls


@pytest.mark.parametrize(
    "after,code",
    [
        (BridgeError("timeout"), "timeout"),
        (page(decision(5, 4)), "verification_failed"),
        (page(decision(4, 5), total=6), "verification_failed"),
        (page(decision(4, 5), model_id="fixture:2"), "verification_failed"),
    ],
)
def test_failed_readback_includes_history_and_never_replays_swap(api, after, code):
    client, tools = api
    client.request.side_effect = [page(decision(5, 4)), REPLY, after]
    with pytest.raises(BridgeError) as exc:
        tools[SWAP](FLOW, 3, "分派", 5, 4)
    assert exc.value.code == code
    assert exc.value.details["history"] == "history.json"
    assert exc.value.details["inspect_before_retry"] is True
    assert [req.args[0] for req in client.request.call_args_list] == [
        "inspect_flows",
        SWAP,
        "inspect_flows",
    ]
