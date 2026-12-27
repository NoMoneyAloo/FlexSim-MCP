"""Tests for stopped, bounded layout operations and independent readback."""

from unittest.mock import Mock

import pytest
from pydantic import validate_call

from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import connections, layout, model

STATE = {"model_id": "m1", "running": 0, "time": 0}
PLACEMENT = {"name": "架台", "object_type": "Rack", "bottom_center": [0, 0, 0.7]}
GRID = {
    "bays": 2,
    "levels": 6,
    "bay_size": 1.6,
    "level_size": 1.2,
    "confirm_empty_regrid": True,
}
ROW = {
    "name": "架台",
    "type": "Rack",
    "bottom_center": [0, 0, 0.7],
    "size": [3.2, 1.5, 7.2],
    "reset": 1,
    "grid": [2, 6, 1, 1.6, 1.2],
}
READ = {**STATE, "items": [ROW]}
ROAD = {"name": "直軌", "start": [0, 0, 9], "end": [0, 3, 9]}


@pytest.fixture
def api():
    client = Mock(explicit=True, version=10)
    client.before.return_value = "history"
    tools = {}

    def tool(func):
        tools[func.__name__.removeprefix("flexsim_")] = validate_call(func)

    for module in (model, connections, layout):
        module.register(tool, client)
    return client, tools


@pytest.mark.parametrize(
    "bad",
    [
        {"size": [1, 2, 3]},
        {"name": "A/1"},
        {"bottom_center": [0, False, 3]},
        {"bottom_center": [1, 2, float("nan")]},
        {"rgb": [1, 0, 2]},
        {"storage": GRID | {"confirm_empty_regrid": False}},
        {"storage": GRID | {"bays": 0}},
        {"storage": GRID | {"bays": 100, "levels": 50}},
        {"object_type": "BasicFR", "storage": GRID},
        {"storage": GRID | {"level_size": -1}},
        {"script": "abc"},
    ],
)
def test_no_unsafe_placement(api, bad):
    client, tools = api
    with pytest.raises(ValueError):
        tools["configure_layout"]([PLACEMENT | bad])
    assert not client.method_calls


def test_multislot_rack(api):
    client, tools = api
    spec = PLACEMENT | {"storage": GRID | {"depth": 1.7, "slots_per_bay": 2}}
    with pytest.raises(BridgeError, match="needs_new_bridge"):
        tools["configure_layout"]([spec])
    assert not client.method_calls
    client.version = 11
    changed = ROW | {"size": [3.2, 1.7, 7.2], "grid": [2, 6, 2, 1.6, 1.2]}
    client.request.side_effect = [STATE, READ, STATE, READ | {"items": [changed]}]
    assert tools["configure_layout"]([spec])["verified"]
    for row in (ROW, changed | {"size": [3.2, 1.5, 7.2]}):
        client.request.side_effect = [STATE, READ, STATE, READ | {"items": [row]}]
        with pytest.raises(BridgeError) as failure:
            tools["configure_layout"]([spec])
        assert failure.value.code == "verification_failed"


@pytest.mark.parametrize(
    "extra",
    [
        {"slots_per_bay": 0},
        {"slots_per_bay": False},
        {"depth": 0},
        {"depth": float("nan")},
        {"slots_per_bay": 20, "bays": 10, "levels": 7},
    ],
)
def test_invalid_rack_specs(api, extra):
    client, tools = api
    client.version = 11
    with pytest.raises(ValueError):
        tools["configure_layout"]([PLACEMENT | {"storage": GRID | extra}])
    assert not client.method_calls


def test_readback(api):
    client, tools = api
    client.request.side_effect = [STATE, READ, STATE, READ]
    result = tools["configure_layout"]([PLACEMENT | {"storage": GRID}])
    assert result["verified"] and result["items"] == [ROW]
    assert [call.args[0] for call in client.request.call_args_list] == [
        "status",
        "layout_read",
        "layout_set",
        "layout_read",
    ]
    client.before.assert_called_once_with("layout_set", READ)


@pytest.mark.parametrize(
    "result",
    [
        BridgeError("timeout"),
        READ | {"items": [ROW | {"grid": [2, 7, 1, 1.6, 1.2]}]},
        READ | {"model_id": "m2"},
        READ | {"items": [ROW | {"reset": 0}]},
    ],
)
def test_uncertain_edit_no_retry(api, result):
    client, tools = api
    client.request.side_effect = [STATE, READ, STATE, result]
    with pytest.raises(BridgeError) as err:
        tools["configure_layout"]([PLACEMENT | {"storage": GRID}])
    assert err.value.details["inspect_before_retry"]
    assert sum(r.args[0] == "layout_set" for r in client.request.call_args_list) == 1


def test_path_and_guards(api):
    client, tools = api
    make = tools["create_guideways"]
    client.request.return_value = STATE
    for seg in [
        [ROAD, ROAD],
        [ROAD | {"end": [0, 0, 9]}],
        [ROAD | {"end": [1, 1, 9]}],
        [ROAD | {"end": [0, 1, 0]}],
    ]:
        with pytest.raises(ValueError):
            make(seg)
    assert not client.before.called
    client.request.side_effect = [
        STATE,
        STATE,
        STATE | {"items": [ROAD | {"type": "StraightPath", "two_way": 1}]},
    ]
    assert make([ROAD])["verified"]
    client.version = 9
    with pytest.raises(BridgeError, match="needs_new_bridge"):
        make([ROAD])
    client.explicit = False
    with pytest.raises(BridgeError, match="connect_required"):
        make([ROAD])


@pytest.mark.parametrize(
    "state,code",
    [
        (STATE | {"time": 1}, "reset_required"),
        (STATE | {"running": 1}, "simulation_running"),
    ],
)
def test_not_reset(api, state, code):
    client, tools = api
    client.request.return_value = state
    with pytest.raises(BridgeError, match=code):
        tools["configure_layout"]([PLACEMENT])
    assert not client.before.called


def test_object_and_empty_link_pages_advance_by_source(api):
    client, tools = api
    client.request.side_effect = lambda *a, **k: {
        "total": 101,
        "objects": [
            {"name": "a", "outputs": []}
            for _ in range(100 - k["offset"] if not k["offset"] else 1)
        ],
    }
    for op in ("list_objects", "get_connections"):
        assert tools[op](offset=0, limit=100)["next_offset"] == 100
        assert tools[op](offset=100, limit=100)["next_offset"] is None
