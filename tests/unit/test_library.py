"""Offline contract checks. Class-path probes and live MCP checks are separate."""

from typing import get_args

import pytest
from pydantic import ValidationError, validate_call

from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import objects
from flexsim_mcp.validation import BASE_KINDS, CLASS_PATHS, Kind, ObjectSpec


class LibraryClient:
    def __init__(self):
        self.version = 3
        self.calls = []
        self.model = {}

    def request(self, op, **params):
        self.calls.append((op, params))
        if op == "library":
            return {
                "groups": ["AGV", "conveyor"],
                "total": 5,
                "classes": [
                    {
                        "name": "ControlPoint",
                        "group": "AGV",
                        "path": "MAIN:/project/library/AGV/ControlPoint",
                    },
                    {
                        "name": "ControlPoint",
                        "group": "other",
                        "path": "MAIN:/project/library/other/ControlPoint",
                    },
                ],
            }
        if op != "create":
            raise AssertionError(op)
        name = params["name"]
        self.model[name] = {
            "name": name,
            "class_path": CLASS_PATHS[params["kind"]],
            "type": params["kind"].split("::")[-1],
            "position": [params[k] for k in ("x", "y", "z")],
        }
        return {"actual_name": name}

    def object(self, name):
        if name not in self.model:
            raise BridgeError("not_found")
        return self.model[name]


@pytest.fixture
def api():
    client = LibraryClient()
    tools = {}

    def capture(fn):
        tools[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)
        return fn

    objects.register(capture, client)
    return client, tools


def test_class_keys_and_paths():
    assert len(set(CLASS_PATHS.values())) == len(CLASS_PATHS) == 39
    assert set(get_args(Kind)) == set(CLASS_PATHS)
    assert ObjectSpec.model_json_schema()["properties"]["object_type"]["enum"] == list(
        CLASS_PATHS
    )
    assert CLASS_PATHS["VisualTool"] == "MAIN:/project/library/VisualTool"
    assert (
        CLASS_PATHS["ASRSvehicle"] == "MAIN:/project/library/taskexecuters/ASRSvehicle"
    )
    assert CLASS_PATHS["Rack"] == "MAIN:/project/library/warehousing/Rack"
    assert (
        CLASS_PATHS["Conveyor::StraightConveyor"]
        == "MAIN:/project/library/conveyor/StraightConveyor"
    )


def test_discovery_is_paginated_and_not_an_implicit_creation_allowlist(api):
    client, tools = api
    result = tools["list_library"](offset=1, limit=2)
    assert client.calls == [("library", {"offset": 1, "limit": 2, "group": ""})]
    assert result["next_offset"] == 3
    known, unknown = result["classes"]
    assert known["creatable"] and known["object_type"] == "AGV::ControlPoint"
    assert not unknown["creatable"] and unknown["object_type"] is None
    assert tools["list_library"](offset=3, limit=2, group="AGV")["next_offset"] is None
    assert client.calls[-1][1]["group"] == "AGV"
    for params in ({"limit": 101}, {"offset": -1}, {"limit": 0}):
        with pytest.raises(ValidationError):
            tools["list_library"](**params)
    for key in (
        "ControlPoint",
        "Conveyor",
        "AGV",
        "FlexSimObject",
        "other::ControlPoint",
    ):
        with pytest.raises(ValidationError):
            tools["create_object"](key, "X")
    assert not client.model


def test_prefixed_keys_require_real_short_class_on_readback(api, monkeypatch):
    client, tools = api
    result = tools["create_objects"](
        [
            {"name": "站點", "object_type": "AGV::ControlPoint"},
            {"name": "輸送帶", "object_type": "Conveyor::StraightConveyor"},
        ]
    )
    assert [r["type"] for r in result["objects"]] == [
        "ControlPoint",
        "StraightConveyor",
    ]
    assert client.calls[0][1]["kind"] == "AGV::ControlPoint"
    monkeypatch.setattr(
        client, "object", lambda name: {"type": "Queue", "position": [0, 0, 0]}
    )
    with pytest.raises(BridgeError) as caught:
        tools["create_object"]("AGV::ControlPoint", "CP2")
    assert caught.value.code == "verification_failed"


def test_old_bridge_rejects_whole_extended_batch_before_any_mutation(api):
    client, tools = api
    client.version = 2
    with pytest.raises(BridgeError) as caught:
        tools["create_objects"](
            [
                {"name": "Q", "object_type": "Queue"},
                {"name": "R", "object_type": "Rack"},
            ]
        )
    assert caught.value.code == "needs_new_bridge"
    with pytest.raises(BridgeError):
        tools["create_object"]("Operator", "工人")
    with pytest.raises(BridgeError):
        tools["list_library"]()
    assert client.calls == []
    for key in BASE_KINDS:
        assert tools["create_object"](key, key)["type"] == key
