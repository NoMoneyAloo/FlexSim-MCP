"""Inspection is a bounded read, never a general tree or code endpoint."""

from copy import deepcopy

import pytest
from pydantic import ValidationError, validate_call

from flexsim_mcp import client as adapter
from flexsim_mcp.launcher import bridge_source
from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import inspection


class Reader:
    def __init__(self):
        self.calls = []
        self.response = {"total": 0, "items": []}

    def request(self, action, **where):
        assert action in adapter.V4_READ
        self.calls.append((action, where))
        return deepcopy(self.response)


@pytest.fixture
def api():
    client = Reader()
    functions = {}

    def register(fn):
        functions[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)

    inspection.register(register, client)
    return client, functions


def test_read_twice_is_stable_and_preserves_names(api):
    reader, tools = api
    row = {"name": "速率", "table": "參數表", "value": 0.75, "status": "ok"}
    reader.response = {"items": [row], "total": 1, "model_id": "fixture:1"}
    for _ in range(2):
        result = tools["get_model_parameter"](name=row["name"], table=row["table"])
        assert result["parameter"] == row and result["model_id"] == "fixture:1"
    assert (
        reader.calls
        == [
            (
                "inspect_parameters",
                {"offset": 0, "limit": 1, "key": "速率", "name": "參數表"},
            )
        ]
        * 2
    )


@pytest.mark.parametrize(
    "operation,field,kwargs",
    [
        ("list_model_parameters", "parameters", {}),
        ("list_groups", "groups", {}),
        ("get_group", "members", {"name": "team"}),
        ("list_lists", "lists", {}),
        ("get_list", "entries", {"name": "items"}),
        ("list_process_flows", "flows", {}),
        ("get_process_flow", "nodes", {"name": "flow"}),
    ],
)
def test_pages_and_invalid_inputs(api, operation, field, kwargs):
    reader, tools = api
    read = tools[operation]
    for bad in ({"offset": -1}, {"limit": 0}, {"limit": 101}, {"offset": 2**31}):
        with pytest.raises(ValidationError):
            read(**kwargs, **bad)
    assert reader.calls == []
    reader.response = {"total": 101, "items": [{"name": "row"}]}
    page = read(**kwargs, offset=99, limit=1)
    assert page["next_offset"] == 100 and page[field] == reader.response["items"]
    assert read(**kwargs, offset=100, limit=1)["next_offset"] is None
    with pytest.raises(BridgeError) as bad_page:
        read(**kwargs, offset=99, limit=2)
    assert bad_page.value.code == "verification_failed"
    reader.response["items"] = []
    assert read(**kwargs, offset=104, limit=1)["next_offset"] is None


def test_object_and_scalar_partitions_are_distinct(api):
    reader, tools = api
    fn = tools["get_list"]
    for value in ("2", 2, "待處理"):
        fn(name="orders", partition=value)
        assert reader.calls[-1][1]["partition"] == value
    fn(name="orders", partition_object="工作站")
    assert reader.calls[-1][1]["other"] == "工作站"
    with pytest.raises(ValueError):
        fn(name="orders", partition=0, partition_object="工作站")
    for bad in (float("nan"), float("inf"), True, [], {}, ""):
        with pytest.raises(ValidationError):
            fn(name="orders", partition=bad)
    assert len(reader.calls) == 4


def test_no_dynamic_path_or_query():
    src = bridge_source("inspection.fs")
    for token in (
        ".pull(",
        ".pushMember(",
        ".evaluate(",
        ".subnodes.assert(",
        "createinstance(",
        "execute",
        ".find(targetName",
        ".find(key",
    ):
        assert token not in src
    assert src.count(".value =") == 1
    write = src.split('if(op=="set_model_parameter" && err==""){', 1)[1]
    assert "Model.parameters[key].value = desired;" in write
    assert src in bridge_source("worker.fs")
    for op in adapter.V4_READ:
        assert f'op=="{op}"' in src


@pytest.mark.parametrize("op", sorted(adapter.V5_WRITE))
def test_edit_requires_explicit_binding_and_bridge_five(op, monkeypatch):
    client = adapter.Client()
    client.version = 4
    client.info = {"instance_id": "fixture"}
    monkeypatch.setattr(adapter, "exchange", lambda *_: pytest.fail("unsafe write"))
    with pytest.raises(BridgeError) as unbound:
        client.request(op)
    assert unbound.value.code == "connect_required"
    client.explicit = True
    with pytest.raises(BridgeError) as legacy:
        client.request(op)
    assert legacy.value.code == "needs_new_bridge"


@pytest.mark.parametrize("op", sorted(adapter.V4_READ))
def test_old_bridge_rejected_before_request(op, monkeypatch):
    client = adapter.Client()
    client.version = 3
    client.info = {"instance_id": "fixture"}
    monkeypatch.setattr(
        adapter, "exchange", lambda *_: pytest.fail("IPC to old worker")
    )
    with pytest.raises(BridgeError) as error:
        client.request(op)
    assert error.value.code == "needs_new_bridge"


@pytest.mark.parametrize(
    "code",
    ["timeout", "instance_closed", "model_changed", "ambiguous_name", "not_found"],
)
def test_inspection_error_is_forwarded_without_retry(monkeypatch, code):
    client = adapter.Client()
    client.info = {"instance_id": "fixture"}
    client.generation = 9
    client.version = 4
    client.explicit = True
    calls = []

    def lost(info, generation, op, params):
        calls.append((generation, op))
        raise BridgeError(code)

    monkeypatch.setattr(adapter, "exchange", lost)
    with pytest.raises(BridgeError) as error:
        client.request("inspect_groups", name="台車")
    assert error.value.code == code
    assert calls == [(9, "inspect_groups")]
    assert client.explicit == (code in ("ambiguous_name", "not_found"))
