"""Paged top-level geometry, native transformed corners and storage occupancy."""

from itertools import product
from unittest.mock import Mock, call

import pytest
from pydantic import ValidationError, validate_call

from flexsim_mcp import client as adapter
from flexsim_mcp.launcher import bridge_source
from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import geometry

BOX = {
    "name": "測試件",
    "path": "MODEL:/測試件",
    "type": "BasicFR",
    "position": [1, 4, 9],
    "size": [4, 2, 3],
    "rotation": [0, 0, 90],
    "center": [3, 3, 10.5],
    "bottom_center": [3, 3, 9],
    # Rotated about the center. The raw location is not one of these corners.
    "corners": [
        [2 + 2 * y, 1 + 4 * x, 9 + 3 * z] for x, y, z in product((0, 1), repeat=3)
    ],
}
GRID = {
    "status": "ok",
    "bays": 2,
    "levels": 3,
    "slots_per_level": 2,
    "slots": 12,
    "storable_slots": 11,
    "slot_items": 0,
    "children": 0,
    "first_slot_size": [1, 2, 1],
}


def page(items, **extra):
    return {
        "model_id": "test:1",
        "length_unit": "centimeter",
        "meters_per_unit": 0.01,
        "items": items,
        "total": len(items),
        "time": 15,
        "running": True,
        **extra,
    }


@pytest.fixture
def registry():
    tools = {}
    client = Mock()

    def register(fn):
        tools[fn.__name__] = validate_call(fn)

    geometry.register(register, client)
    return client, tools


@pytest.fixture
def api(registry):
    client, tools = registry
    return client, tools["flexsim_get_geometry"]


@pytest.fixture
def contents(registry):
    client, tools = registry
    return client, tools["flexsim_get_storage_contents"]


def test_single_rotated_offset_box_matches_world_extrema(api):
    client, get = api
    client.request.return_value = page([BOX])
    first = get(name="測試件")
    assert get(name="測試件") == first
    assert first["next_offset"] is None and first["meters_per_unit"] == 0.01
    assert first["rotation_unit"] == "degrees" and first["model_id"] == "test:1"
    row = first["items"][0]
    assert row["source"] == "Object.size" and row["length_unit"] == "centimeter"
    assert row["origin"] == [2, 1, 9] and row["position"] == BOX["position"]
    assert row["size"] == BOX["size"] and row["rotation"] == BOX["rotation"]
    assert row["world_bounds"] == {"min": [2, 1, 9], "max": [4, 5, 12]}
    assert (
        client.method_calls
        == [call.request("geometry", name="測試件", offset=0, limit=100)] * 2
    )


def test_geometry_page_boundaries_and_rejected_offsets(api):
    client, get = api
    client.request.side_effect = [
        page([BOX] * 100, total=101),
        page([BOX], total=101),
        page([], total=101),
    ]
    assert get()["next_offset"] == 100
    assert get(offset=100)["next_offset"] is None
    assert get(offset=110)["items"] == []
    for args in ({"name": ""}, {"offset": -1}, {"offset": True}, {"limit": 101}):
        with pytest.raises(ValidationError):
            get(**args)
    assert client.request.call_count == 3


@pytest.mark.parametrize(
    "response",
    [
        page([BOX], total=2),
        page([BOX], length_unit=""),
        page([BOX], meters_per_unit=False),
        page([BOX], meters_per_unit=float("inf")),
        page([BOX | {"name": "另一件"}]),
        page([BOX, BOX]),
    ],
)
def test_malformed_page_or_wrong_identity_never_verified(api, response):
    client, get = api
    client.request.return_value = response
    with pytest.raises(BridgeError) as error:
        get(name=BOX["name"])
    assert error.value.code == "verification_failed"


@pytest.mark.parametrize(
    "invalid", [None, [1, 1], [0, 2, 3], [1, False, 3], [1, 2, float("nan")]]
)
def test_unknown_size_does_not_hide_valid_neighbors_or_invent_bounds(api, invalid):
    client, get = api
    client.request.return_value = page([BOX | {"size": invalid}, BOX])
    bad, known = get()["items"]
    assert bad["status"] == "unsupported" and bad["reason"] == "invalid_size"
    assert "world_bounds" not in bad and "size" not in bad
    assert known["status"] == "ok"


def test_malformed_corners_do_not_fall_back_to_unrotated_box(api):
    client, get = api
    client.request.return_value = page(
        [
            BOX | {"corners": BOX["corners"][:7]},
            BOX | {"corners": [[0, 0, 0]] * 8},
        ]
    )
    first, second = get()["items"]
    assert first["reason"] == "invalid_corners"
    assert second["reason"] == "degenerate_bounds"
    assert all("world_bounds" not in row for row in (first, second))


@pytest.mark.parametrize("kind", ["Rack", "FloorStorage"])
def test_native_slots_are_distinct_from_assigned_and_storable_counts(api, kind):
    client, get = api
    client.request.return_value = page(
        [
            BOX | {"type": kind, "storage": GRID | stats}
            for stats in ({}, {"slot_items": 1}, {"children": 1}, {"levels": None})
        ]
    )
    rows = [row["storage"] for row in get()["items"]]
    assert [row["empty"] for row in rows] == [True, False, False, True]
    assert rows[0]["storable_slots"] == 11 and rows[0]["slots"] == 12
    assert rows[-1]["levels"] is None


@pytest.mark.parametrize(
    "data",
    [None, {"status": "scan_limit"}, GRID | {"slots": 10}, GRID | {"slot_items": -1}],
)
def test_unknown_storage_never_claims_empty(api, data):
    client, get = api
    client.request.return_value = page([BOX | {"type": "Rack", "storage": data}])
    row = get()["items"][0]
    assert row["status"] == "ok" and row["storage"]["status"] == "unsupported"
    assert "empty" not in row["storage"] and "slots" not in row["storage"]


@pytest.mark.parametrize(
    "code", ["not_found", "ambiguous_name", "model_changed", "timeout"]
)
def test_bridge_failure_does_not_retry(api, code):
    client, get = api
    client.request.side_effect = BridgeError(code)
    with pytest.raises(BridgeError) as error:
        get(name=BOX["name"])
    assert error.value.code == code and client.request.call_count == 1


@pytest.mark.parametrize("op", ["geometry", "storage_contents"])
def test_legacy_client_refuses_geometry_before_transport(monkeypatch, op):
    client = adapter.Client()
    client.info = {"instance_id": "test"}
    client.version = 9
    monkeypatch.setattr(adapter, "exchange", lambda *_: pytest.fail("legacy IPC"))
    with pytest.raises(BridgeError) as error:
        client.request(op)
    assert error.value.code == "needs_new_bridge"


def test_control_point_has_a_pose_but_no_physical_bounds():
    raw = BOX | {"type": "ControlPoint", "size": [0, 0, 0]}
    result = geometry._measure(raw, "meter")
    assert result["shape"] == "point" and result["status"] == "ok"
    assert result["position"] == raw["position"] and "world_bounds" not in result
    assert geometry._measure(raw | {"type": "Rack"}, "meter")["status"] == "unsupported"


def test_geometry_handler_only_reads_native_properties():
    src = bridge_source("geometry.fs")
    assert src in bridge_source("worker.fs")
    for token in (
        ".setSize(",
        ".setLocation(",
        ".setProperty(",
        ".evaluate(",
        ".find(targetName",
    ):
        assert token not in src
    # These native accessors recreate a virtual item. They must remain guarded.
    guard = src.index("if(invRecord.isVirtual)")
    for accessor in ("invRecord.item", "invRecord.storageItem"):
        assert src.index(accessor) > guard


ENTRY = {
    "bay": 1,
    "level": 2,
    "slot": 1,
    "rank": 1,
    "item_name": "棧板甲",
    "status": "stored",
}


def inventory(items, **extra):
    return page(items, name="貨架甲", type="Rack") | extra


def test_contents_preserve_native_rank_and_distinguish_reservations(contents):
    client, get = contents
    rows = [
        ENTRY,
        ENTRY | {"rank": 2, "status": "assigned", "item_name": "棧板乙"},
        ENTRY | {"slot": 2, "status": "virtual", "item_name": None},
        ENTRY | {"bay": 2, "status": "unresolved", "item_name": None},
    ]
    client.request.side_effect = [
        inventory(rows[:2], total=4),
        inventory(rows[2:], total=4),
        inventory([], total=4),
    ]
    first = get("貨架甲", limit=2)
    last = get("貨架甲", limit=2, offset=first["next_offset"])
    assert first["next_offset"] == 2 and last["next_offset"] is None
    assert first["items"] + last["items"] == rows
    assert get("貨架甲", offset=4)["items"] == []
    assert client.method_calls == [
        call.request("storage_contents", name="貨架甲", offset=0, limit=2),
        call.request("storage_contents", name="貨架甲", offset=2, limit=2),
        call.request("storage_contents", name="貨架甲", offset=4, limit=100),
    ]


@pytest.mark.parametrize(
    "response",
    [
        inventory([ENTRY], name="另一座"),
        inventory([], type="BasicFR"),
        inventory([ENTRY], total=3),
        inventory([ENTRY, ENTRY]),
        inventory([ENTRY | {"rank": 2}, ENTRY]),
        inventory([ENTRY | {"bay": 0}]),
        inventory([ENTRY | {"slot": True}]),
        inventory([ENTRY | {"status": "virtual"}]),
        inventory([ENTRY | {"item_name": None}]),
        inventory([ENTRY | {"status": "unknown"}]),
    ],
)
def test_storage_contents_rejects_bad_shape_or_identity(contents, response):
    client, get = contents
    client.request.return_value = response
    with pytest.raises(BridgeError) as error:
        get("貨架甲")
    assert error.value.code == "verification_failed"
    assert client.request.call_count == 1


@pytest.mark.parametrize(
    "code", ["unsupported_object", "scan_limit", "timeout", "ambiguous_name"]
)
def test_storage_errors_are_not_empty_pages(contents, code):
    client, get = contents
    client.request.side_effect = BridgeError(code)
    with pytest.raises(BridgeError) as error:
        get("貨架甲")
    assert error.value.code == code
    assert client.request.call_count == 1


def test_storage_requires_valid_name_and_bounded_page(contents):
    client, get = contents
    for args in (
        {},
        {"name": ""},
        {"name": "貨架甲", "limit": 101},
        {"name": "貨架甲", "offset": -1},
    ):
        with pytest.raises(ValidationError):
            get(**args)
    assert not client.method_calls
