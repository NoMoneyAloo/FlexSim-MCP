"""Bridge 7 Process Flow graph operations and complete readback guards."""

from unittest.mock import Mock, call

import pytest
from pydantic import validate_call

from flexsim_mcp import client as adapter
from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import flow_build

FLOW = "新流程"
READ = "inspect_flows"
CREATE = "create_process_flow"
DELETE = "delete_process_flow"
ADD = "create_process_flow_activity"
REMOVE = "delete_process_flow_activity"
CONNECT = "connect_process_flow_activities"
DISCONNECT = "disconnect_process_flow_activities"
RECONNECT = "reconnect_process_flow_activities"
REPLY = {"model_id": "fixture:1"}
EMPTY = {"name": FLOW, "node_count": 1}
OTHER = {"name": "原本的圖", "node_count": 2}
DISPLAY = {"id": 1, "name": "Displays", "type": "DisplayBlock", "edges": []}
LEFT = {"id": 2, "name": "左", "type": "Delay", "edges": []}
RIGHT = {"id": 3, "name": "右", "type": "Delay", "edges": []}
EXIT = {"id": 4, "name": "完成", "type": "Sink", "edges": []}
PORT1 = {"kind": "port", "port": 1, "target": 2}
PORT2 = {"kind": "port", "port": 2, "target": 3}
BRANCH = {
    "id": 1,
    "name": "分流",
    "type": "Decide",
    "x": 10,
    "y": 20,
    "decision_port": 2,
    "edges": [PORT1, PORT2],
}
ALTS = [BRANCH, LEFT, RIGHT, EXIT]


def page(items, **changes):
    return {
        "name": FLOW,
        **REPLY,
        "total": len(items),
        "items": items,
        "time": 0,
        "running": False,
        **changes,
    }


@pytest.fixture
def api():
    tools = {}
    client = Mock(explicit=True, version=7)
    client.before.return_value = "history_path"

    def tool(fn):
        tools[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)

    flow_build.register(tool, client)
    return client, tools


@pytest.mark.parametrize("op", [CREATE, DELETE, REMOVE, DISCONNECT, RECONNECT])
def test_v7_transport_guard(monkeypatch, op):
    client = adapter.Client()
    client.version = 6
    client.info = {"instance_id": "test"}
    monkeypatch.setattr(adapter, "exchange", lambda *_: pytest.fail("unsafe write"))
    for explicit, code in [(False, "connect_required"), (True, "needs_new_bridge")]:
        client.explicit = explicit
        with pytest.raises(BridgeError) as caught:
            client.request(op)
        assert caught.value.code == code


@pytest.mark.parametrize(
    "op,args",
    [
        (CREATE, ()),
        (DELETE, (True,)),
        (REMOVE, (1, "分流", True)),
        (ADD, ("Decide", "分流", 10, 20)),
        (DISCONNECT, (1, 2, "分流", "左")),
        (RECONNECT, (1, 2, "分流", "左", 4, "完成")),
    ],
)
def test_requires_explicit_bridge_7(api, op, args):
    client, tools = api
    client.explicit = False
    with pytest.raises(BridgeError, match="connect_required"):
        tools[op](FLOW, *args)
    client.explicit = True
    client.version = 6
    with pytest.raises(BridgeError, match="needs_new_bridge"):
        tools[op](FLOW, *args)
    assert not client.method_calls


@pytest.mark.parametrize("op,args", [(DELETE, ()), (REMOVE, (2, "左"))])
def test_explicit_delete_confirmation(api, op, args):
    client, tools = api
    with pytest.raises(BridgeError, match="confirmation_required"):
        tools[op](FLOW, *args, confirm=False)
    for val in (1, "true", None):
        with pytest.raises(ValueError):
            tools[op](FLOW, *args, confirm=val)
    assert not client.method_calls


def test_create_and_verify_every_catalog_page(api):
    client, tools = api
    rows = [OTHER | {"name": str(i)} for i in range(100)]
    client.request.side_effect = [
        page(rows),
        REPLY,
        page(rows, total=101),
        page([EMPTY], total=101),
        page([DISPLAY]),
    ]
    result = tools[CREATE](FLOW)
    assert result["nodes"] == [DISPLAY] and result["verified"]
    client.before.assert_called_once_with(CREATE, {"name": FLOW, "flows": rows})
    assert client.request.call_args_list == [
        call(READ, offset=0, limit=100),
        call(CREATE, name=FLOW, flow_count=100),
        call(READ, offset=0, limit=100),
        call(READ, offset=100, limit=100),
        call(READ, name=FLOW, offset=0, limit=100),
    ]


@pytest.mark.parametrize("nodes", [[], [DISPLAY]])
def test_delete_empty_graph(api, nodes):
    client, tools = api
    row = EMPTY | {"node_count": len(nodes)}
    client.request.side_effect = [
        page([row, OTHER]),
        page(nodes),
        REPLY,
        page([OTHER]),
    ]
    result = tools[DELETE](FLOW, True)
    assert result["removed"] == FLOW and result["flow_count"] == 1
    assert client.before.call_args.args[1]["nodes"] == nodes
    assert client.request.call_args_list[2] == call(
        DELETE, name=FLOW, node_count=len(nodes), flow_count=2, confirmed=1
    )


@pytest.mark.parametrize(
    "op,pages,code",
    [
        (CREATE, [page([EMPTY])], "duplicate_name"),
        (CREATE, [page([], time=3)], "reset_required"),
        (DELETE, [page([], running=True)], "simulation_running"),
        (DELETE, [page([])], "not_found"),
        (DELETE, [page([EMPTY, EMPTY])], "ambiguous_name"),
        (DELETE, [page([EMPTY]), page([])], "flow_changed"),
        (DELETE, [page([EMPTY]), page([BRANCH])], "flow_not_empty"),
    ],
)
def test_catalog_guard(api, op, pages, code):
    client, tools = api
    client.request.side_effect = pages
    with pytest.raises(BridgeError, match=code):
        tools[op](FLOW, **({"confirm": True} if op == DELETE else {}))
    client.before.assert_not_called()


@pytest.mark.parametrize(
    "after",
    [
        [page([EMPTY])],
        [page([OTHER, EMPTY]), page([BRANCH])],
        [page([OTHER, EMPTY]), page([], model_id="fixture:2")],
        [BridgeError("timeout")],
    ],
)
def test_create_failure_preserves_history_and_never_replays(api, after):
    client, tools = api
    client.request.side_effect = [page([OTHER]), REPLY, *after]
    with pytest.raises(BridgeError) as caught:
        tools[CREATE](FLOW)
    assert caught.value.details["history"] == "history_path"
    assert caught.value.details["inspect_before_retry"]
    assert [c.args[0] for c in client.request.call_args_list].count(CREATE) == 1


@pytest.mark.parametrize("kwargs,port", [({}, 1), ({"decision_port": 2}, 2)])
def test_decide_creation(api, kwargs, port):
    client, tools = api
    node = BRANCH | {"decision_port": port, "edges": []}
    client.request.side_effect = [page([]), REPLY, page([node])]
    result = tools[ADD](FLOW, "Decide", "分流", 10, 20, **kwargs)
    assert result["node"] == node
    assert client.request.call_args_list[1].kwargs["decision_port"] == port
    assert "decision_time" not in client.request.call_args_list[1].kwargs


def test_decide_arguments_and_readback(api):
    client, tools = api
    for val in (0, 3, True, "1", "return 2;"):
        with pytest.raises(ValueError):
            tools[ADD](FLOW, "Decide", "分流", 10, 20, decision_port=val)
    with pytest.raises(ValueError):
        tools[ADD](FLOW, "Sink", "完成", 10, 20, decision_port=1)
    assert not client.method_calls
    client.request.side_effect = [page([]), REPLY, page([BRANCH | {"edges": []}])]
    with pytest.raises(BridgeError) as caught:
        tools[ADD](FLOW, "Decide", "分流", 10, 20)
    assert caught.value.code == "verification_failed"


@pytest.mark.parametrize("time", [1, 1_000_000_000])
@pytest.mark.parametrize("port", [1, 2])
def test_decide_switch_time(api, time, port):
    client, tools = api
    node = BRANCH | {"decision_port": port, "decision_time": time, "edges": []}
    client.request.side_effect = [page([]), REPLY, page([node])]
    result = tools[ADD](
        FLOW, "Decide", "分流", 10, 20, decision_port=port, decision_time=time
    )
    assert result["node"] == node
    assert client.request.call_args_list[1].kwargs["decision_time"] == time


def test_decide_time_guards_and_readback(api):
    client, tools = api
    for val in (0, 1_000_000_001, -3, 1.1, True, "1", "return 2;"):
        with pytest.raises(ValueError):
            tools[ADD](FLOW, "Decide", "分流", 10, 20, decision_time=val)
    with pytest.raises(ValueError):
        tools[ADD](FLOW, "Sink", "完成", 10, 20, decision_time=1)
    assert not client.method_calls
    client.request.side_effect = [page([]), REPLY, page([BRANCH | {"edges": []}])]
    with pytest.raises(BridgeError) as caught:
        tools[ADD](FLOW, "Decide", "分流", 10, 20, decision_port=2, decision_time=5)
    assert caught.value.code == "verification_failed"


def test_decide_append_second_branch(api):
    client, tools = api
    one = BRANCH | {"edges": [PORT1]}
    client.request.side_effect = [page([one, LEFT, RIGHT]), REPLY, page(ALTS[:3])]
    result = tools[CONNECT](FLOW, 1, 3, "分流", "右")
    assert result["source"] == BRANCH and result["edge"] == PORT2
    assert client.request.call_args_list[1] == call(
        CONNECT,
        name=FLOW,
        node_count=3,
        source_id=1,
        target_id=3,
        key="分流",
        other="右",
        source_type="Decide",
        target_type="Delay",
        edge_kind="auto",
        port=2,
        source_outputs=1,
        target_inputs=0,
    )


def test_port_merge(api):
    client, tools = api
    join = PORT1 | {"target": 4}
    first = LEFT | {"edges": [join]}
    second = RIGHT | {"edges": [join]}
    client.request.side_effect = [
        page([BRANCH, first, RIGHT, EXIT]),
        REPLY,
        page([BRANCH, first, second, EXIT]),
    ]
    result = tools[CONNECT](FLOW, 3, 4, "右", "完成")
    assert result["edge"] == join
    assert client.request.call_args_list[1].kwargs["target_inputs"] == 1


def test_remove_first_decide_edge_renumbers_second(api):
    client, tools = api
    one = BRANCH | {"edges": [PORT2 | {"port": 1}]}
    client.request.side_effect = [page(ALTS), REPLY, page([one, LEFT, RIGHT, EXIT])]
    result = tools[DISCONNECT](FLOW, 1, 2, "分流", "左")
    assert result["source"] == one and result["edge"] == PORT1
    params = client.request.call_args_list[1].kwargs
    assert params["port"] == 1 and params["edge_kind"] == "port"


def test_reconnect_branch_preserves_rank(api):
    client, tools = api
    replace = PORT1 | {"target": 4}
    changed = BRANCH | {"edges": [replace, PORT2]}
    client.request.side_effect = [page(ALTS), REPLY, page([changed, LEFT, RIGHT, EXIT])]
    result = tools[RECONNECT](FLOW, 1, 2, "分流", "左", 4, "完成")
    assert result["source"] == changed and result["edge"] == replace
    assert result["target"] == EXIT and result["previous_target"] == LEFT
    params = client.request.call_args_list[1].kwargs
    assert params["new_target_name"] == "完成" and params["new_target_id"] == 4
    assert params["target_inputs"] == 1 and params["new_target_inputs"] == 0
    assert params["source_outputs"] == 2 and params["port"] == 1


def test_reconnect_stacked_to_spaced(api):
    client, tools = api
    prior = LEFT | {"edges": [{"kind": "next", "target": 3}]}
    changed = LEFT | {"edges": [PORT1 | {"target": 4}]}
    client.request.side_effect = [
        page([DISPLAY, prior, RIGHT, EXIT]),
        REPLY,
        page([DISPLAY, changed, RIGHT, EXIT]),
    ]
    result = tools[RECONNECT](FLOW, 2, 3, "左", "右", 4, "完成")
    assert client.request.call_args_list[1].kwargs["edge_kind"] == "next"
    assert result["edge"]["kind"] == "port"


def test_deleting_unlinked_node_renumbers_edges(api):
    client, tools = api
    branch = BRANCH | {"edges": [PORT1 | {"target": 3}, PORT2 | {"target": 4}]}
    client.request.side_effect = [
        page([branch, LEFT, RIGHT, EXIT]),
        REPLY,
        page([BRANCH, RIGHT | {"id": 2}, EXIT | {"id": 3}]),
    ]
    result = tools[REMOVE](FLOW, 2, "左", True)
    assert result["removed"] == LEFT and result["node_count"] == 3
    assert client.request.call_args_list[1] == call(
        REMOVE,
        name=FLOW,
        node_count=4,
        key="左",
        node_id=2,
        node_type="Delay",
        confirmed=1,
    )


@pytest.mark.parametrize("rank", [1, 2])
def test_refuse_deletion_when_ranks_can_shift_onto_another_same_named_node(api, rank):
    client, tools = api
    client.request.return_value = page([EXIT | {"id": i} for i in (1, 2)])
    with pytest.raises(BridgeError, match="ambiguous_name"):
        tools[REMOVE](FLOW, rank, "完成", True)
    client.before.assert_not_called()


@pytest.mark.parametrize("source,target", [(1, 2), (2, 1)])
def test_decide_edges_must_be_ports_in_both_directions(api, source, target):
    client, tools = api
    nodes = [BRANCH | {"edges": []}, LEFT]
    src, dst = nodes[source - 1], nodes[target - 1]
    args = (FLOW, source, target, src["name"], dst["name"])
    stacked = nodes.copy()
    stacked[source - 1] = src | {"edges": [{"kind": "next", "target": target}]}
    client.request.side_effect = [page(stacked), page(nodes), REPLY, page(stacked)]
    with pytest.raises(BridgeError, match="unsupported_outputs"):
        tools[DISCONNECT](*args)
    client.before.assert_not_called()
    with pytest.raises(BridgeError) as caught:
        tools[CONNECT](*args)
    assert caught.value.code == "verification_failed"
    assert caught.value.details["inspect_before_retry"]


def test_reconnect_to_decide_must_not_be_stacked(api):
    client, tools = api
    gate = BRANCH | {"edges": []}
    old = LEFT | {"edges": [PORT1 | {"target": 3}]}
    bad = LEFT | {"edges": [{"kind": "next", "target": 1}]}
    client.request.side_effect = [
        page([gate, old, RIGHT]),
        REPLY,
        page([gate, bad, RIGHT]),
    ]
    with pytest.raises(BridgeError) as caught:
        tools[RECONNECT](FLOW, 2, 3, "左", "右", 1, "分流")
    assert caught.value.code == "verification_failed"
    assert caught.value.details["inspect_before_retry"]


@pytest.mark.parametrize(
    "op,args,code",
    [
        (REMOVE, (1, "分流", True), "connected_activity"),
        (REMOVE, (3, "右", True), "connected_activity"),
        (REMOVE, (4, "舊名稱", True), "flow_changed"),
        (CONNECT, (1, 4, "分流", "完成"), "already_connected"),
        (CONNECT, (2, 1, "左", "分流"), "flow_cycle"),
        (DISCONNECT, (1, 4, "分流", "完成"), "not_connected"),
        (RECONNECT, (1, 2, "分流", "左", 3, "右"), "already_connected"),
        (RECONNECT, (1, 2, "分流", "左", 4, "未知"), "flow_changed"),
        (RECONNECT, (1, 2, "分流", "左", 5, "完成"), "not_found"),
    ],
)
def test_preflight_guards(api, op, args, code):
    client, tools = api
    client.request.return_value = page(ALTS)
    with pytest.raises(BridgeError, match=code):
        tools[op](FLOW, *args)
    client.before.assert_not_called()


def test_refuse_cycle_via_second_branch_and_stacked_merge(api):
    client, tools = api
    right = RIGHT | {"edges": [{"kind": "next", "target": 4}]}
    client.request.return_value = page([BRANCH, LEFT, right, EXIT])
    with pytest.raises(BridgeError, match="flow_cycle"):
        tools[RECONNECT](FLOW, 3, 4, "右", "完成", 1, "分流")
    with pytest.raises(BridgeError, match="already_connected"):
        tools[CONNECT](FLOW, 2, 4, "左", "完成")
    client.before.assert_not_called()


@pytest.mark.parametrize(
    "op,args,after",
    [
        (DISCONNECT, (1, 2, "分流", "左"), page(ALTS)),
        (RECONNECT, (1, 2, "分流", "左", 4, "完成"), BridgeError("timeout")),
        (REMOVE, (4, "完成", True), page([BRANCH, LEFT, RIGHT | {"name": "改名"}])),
    ],
)
def test_ambiguous_result_does_not_replay(api, op, args, after):
    client, tools = api
    client.request.side_effect = [page(ALTS), REPLY, after]
    with pytest.raises(BridgeError) as caught:
        tools[op](FLOW, *args)
    assert caught.value.details["history"] == "history_path"
    assert caught.value.details["inspect_before_retry"]
    assert [c.args[0] for c in client.request.call_args_list] == [READ, op, READ]
