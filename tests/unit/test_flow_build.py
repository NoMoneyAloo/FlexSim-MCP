"""Guarded creation and connection of simple Process Flow activities."""

from unittest.mock import Mock, call

import pytest
from pydantic import validate_call

from flexsim_mcp import client as adapter
from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import flow_build

FLOW = "新流程"
READ = "inspect_flows"
CREATE = "create_process_flow_activity"
CONNECT = "connect_process_flow_activities"
REPLY = {"model_id": "fixture:1"}
SOURCE = {
    "id": 1,
    "name": "輸入",
    "type": "InterArrivalSource",
    "x": 20,
    "y": -30,
    "inter_arrival_time": 5.5,
    "arrival_at_time_zero": 0,
    "edges": [],
}
WAIT = {
    "id": 2,
    "name": "緩衝",
    "type": "Delay",
    "x": 20,
    "y": -30,
    "delay_kind": "constant",
    "delay": 0,
    "edges": [],
}
SINK = {"id": 3, "name": "出口", "type": "Sink", "x": 20, "y": -30, "edges": []}
CHAIN = [SOURCE, WAIT, SINK]
NEXT = {"kind": "next", "target": 2}
PORT = {"kind": "port", "port": 1, "target": 2}


def page(nodes, **changes):
    return {
        "name": FLOW,
        **REPLY,
        "total": len(nodes),
        "items": nodes,
        "time": 0,
        "running": False,
        **changes,
    }


@pytest.mark.parametrize("operation", [CREATE, CONNECT])
def test_v6_only_mutations(monkeypatch, operation):
    client = adapter.Client()
    client.version = 5
    client.info = {"instance_id": "test"}
    monkeypatch.setattr(adapter, "exchange", lambda *_: pytest.fail("unsafe write"))
    with pytest.raises(BridgeError) as rejected:
        client.request(operation)
    assert rejected.value.code == "connect_required"
    client.explicit = True
    with pytest.raises(BridgeError) as rejected:
        client.request(operation)
    assert rejected.value.code == "needs_new_bridge"


@pytest.fixture
def api():
    tools = {}
    client = Mock(explicit=True, version=6)
    client.before.return_value = "record"

    def tool(fn):
        tools[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)

    flow_build.register(tool, client)
    return client, tools[CREATE], tools[CONNECT]


@pytest.mark.parametrize(
    "node,kwargs",
    [
        (SOURCE, {"inter_arrival_time": 5.5, "arrival_at_time_zero": False}),
        (WAIT, {"delay": 0}),
        (SINK, {}),
    ],
)
def test_create_and_verify_all_activity_kinds(api, node, kwargs):
    client, create, _ = api
    prior = CHAIN[: node["id"] - 1]
    actual = node | {"y": -30.000001}
    client.request.side_effect = [page(prior), REPLY, page(prior + [actual])]
    result = create(FLOW, node["type"], node["name"], 20, -30, **kwargs)
    request = {
        "key": node["type"],
        "other": node["name"],
        "x": 20,
        "y": -30,
        "delay": 0,
        "inter_arrival_time": kwargs.get("inter_arrival_time", 0),
        "arrival_at_time_zero": int(kwargs.get("arrival_at_time_zero", True)),
    }
    assert client.method_calls == [
        call.request(READ, name=FLOW, offset=0, limit=100),
        call.before(CREATE, {"name": FLOW, "nodes": prior, "requested": request}),
        call.request(CREATE, name=FLOW, node_count=len(prior), **request),
        call.request(READ, name=FLOW, offset=0, limit=100),
    ]
    assert (
        result["node"] == actual
        and result["verified"]
        and result["history"] == "record"
    )


def test_invalid_config_before_read(api):
    client, create, _ = api
    for kind, kwargs in (
        ("Sink", {"delay": 1}),
        ("Sink", {"arrival_at_time_zero": False}),
        ("Sink", {"inter_arrival_time": 1}),
        ("Delay", {}),
        ("Delay", {"delay": -1}),
        ("Delay", {"delay": "foo()"}),
        ("Delay", {"delay": float("nan")}),
        ("InterArrivalSource", {}),
        ("InterArrivalSource", {"inter_arrival_time": 0}),
        ("InterArrivalSource", {"inter_arrival_time": True}),
        ("Unknown", {}),
    ):
        with pytest.raises(ValueError):
            create(FLOW, kind, "節點", 0, 0, **kwargs)
    with pytest.raises(ValueError):
        create(FLOW, "Sink", "../bad", 0, 0)
    assert not client.method_calls


def test_guards_before_edit(api):
    client, create, connect = api
    for field, invalid, message in [
        ("version", 5, "needs_new_bridge"),
        ("explicit", False, "connect_required"),
    ]:
        prior = getattr(client, field)
        setattr(client, field, invalid)
        with pytest.raises(BridgeError, match=message):
            create(FLOW, "Sink", "出口", 10, 30)
        setattr(client, field, prior)
    with pytest.raises(BridgeError, match="flow_cycle"):
        connect(FLOW, 1, 1, "A", "A")
    assert not client.method_calls
    for response, message in [
        (page(CHAIN), "duplicate_name"),
        (page([], running=True), "simulation_running"),
        (page([], time=1), "reset_required"),
        (page([WAIT]), "verification_failed"),
    ]:
        client.request.return_value = response
        with pytest.raises(BridgeError) as e:
            create(FLOW, "Sink", "出口", 10, 30)
        assert e.value.code == message
    client.before.assert_not_called()


@pytest.mark.parametrize("edge", [PORT, NEXT])
def test_connect_across_pages_and_verify_one_edge(api, edge):
    client, _, connect = api
    first = [SOURCE] + [SINK | {"id": i} for i in range(2, 101)]
    target = WAIT | {"id": 101}
    expected = edge | {"target": 101}
    updated = SOURCE | {"edges": [expected]}
    client.request.side_effect = [
        page(first, total=101),
        page([target], total=101),
        REPLY,
        page([updated, *first[1:]], total=101),
        page([target], total=101),
    ]
    result = connect(FLOW, 1, 101, "輸入", "緩衝")
    assert result["edge"] == expected and result["source"] == updated
    assert result["target"] == target and result["verified"]
    reads = [call(READ, name=FLOW, limit=100, offset=i) for i in (0, 100)]
    assert client.request.call_args_list == [
        *reads,
        call(
            CONNECT,
            name=FLOW,
            node_count=101,
            source_id=1,
            target_id=101,
            key="輸入",
            other="緩衝",
            source_type="InterArrivalSource",
            target_type="Delay",
        ),
        *reads,
    ]


@pytest.mark.parametrize(
    "nodes,code",
    [
        ([SOURCE], "not_found"),
        ([SOURCE, WAIT | {"name": "changed"}], "flow_changed"),
        ([SOURCE, WAIT | {"type": "InterArrivalSource"}], "unsupported_activity"),
        ([SOURCE | {"type": "Sink"}, WAIT], "unsupported_activity"),
        ([SOURCE, WAIT | {"type": "List"}], "unsupported_activity"),
        ([SOURCE | {"edges": [NEXT]}, WAIT], "already_connected"),
        ([SOURCE, WAIT, SINK | {"edges": [PORT]}], "already_connected"),
        (
            [
                SOURCE | {"type": "Delay"},
                WAIT | {"edges": [NEXT | {"target": 3}]},
                SINK | {"type": "Delay", "edges": [PORT | {"target": 1}]},
            ],
            "flow_cycle",
        ),
        ([SOURCE, WAIT | {"edges": [NEXT | {"target": None}]}], "unresolved_edge"),
    ],
)
def test_stale_or_unsafe_topology(api, nodes, code):
    client, _, connect = api
    client.request.return_value = page(nodes)
    with pytest.raises(BridgeError, match=code):
        connect(FLOW, 1, 2, "輸入", "緩衝")
    client.before.assert_not_called()
    assert client.request.call_count == 1


@pytest.mark.parametrize(
    "after",
    [
        page([SOURCE | {"edges": [NEXT, PORT]}, WAIT]),
        page([SOURCE | {"edges": [NEXT]}, WAIT | {"delay": 2}]),
        page([SOURCE | {"edges": [NEXT]}, WAIT], model_id="fixture:2"),
        BridgeError("timeout"),
    ],
)
def test_connection_readback_failure_never_replays(api, after):
    client, _, connect = api
    client.request.side_effect = [page([SOURCE, WAIT]), REPLY, after]
    with pytest.raises(BridgeError) as e:
        connect(FLOW, 1, 2, "輸入", "緩衝")
    assert e.value.details["history"] == "record"
    assert e.value.details["inspect_before_retry"]
    assert [c.args[0] for c in client.request.call_args_list] == [READ, CONNECT, READ]


@pytest.mark.parametrize(
    "change",
    [
        {"x": 18},
        {"delay_kind": "expression"},
        {"delay": 3},
        {"edges": [NEXT]},
    ],
)
def test_created_activity_must_match_requested_configuration(api, change):
    client, create, _ = api
    client.request.side_effect = [page([SOURCE]), REPLY, page([SOURCE, WAIT | change])]
    with pytest.raises(BridgeError) as e:
        create(FLOW, "Delay", "緩衝", 20, -30, delay=0)
    assert (
        e.value.code == "verification_failed" and e.value.details["history"] == "record"
    )
    assert [c.args[0] for c in client.request.call_args_list] == [READ, CREATE, READ]
