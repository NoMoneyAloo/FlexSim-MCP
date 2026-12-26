"""Use paged catalogues to verify one-shot resource creation and renames."""

import pytest
from pydantic import validate_call

from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import resource_names

EMPTY = {
    "type": "General",
    "scope": "global",
    "fields": [],
    "field_count": 0,
    "content": 0,
    "backorders": 0,
}


class Catalog:
    explicit = True
    version = 5
    failure = None

    def __init__(self):
        self.state = {"time": 0, "running": False, "model_id": "fixture:1"}
        self.groups = [{"name": f"G{i}", "count": i} for i in range(101)]
        self.lists = [EMPTY | {"name": "貨物", "type": "Item", "content": 9}]
        self.history = []
        self.writes = []

    def before(self, op, data):
        self.history.append((op, data))
        return "record"

    def request(self, op, **args):
        if op in ("inspect_groups", "inspect_lists"):
            rows = self.groups if op == "inspect_groups" else self.lists
            i = args["offset"]
            return self.state | {
                "total": len(rows),
                "items": rows[i : i + args["limit"]],
            }
        self.writes.append(op)
        assert self.history[-1][0] == op
        if self.failure == "timeout":
            raise BridgeError("timeout")
        if op == "create_global_list":
            self.lists.append(EMPTY | {"name": args["name"]})
        elif op == "rename_group":
            assert args["prior_count"] == 100
            self.groups[-1] = {"name": args["other"], "count": 100}
        else:
            assert op == "rename_global_list"
            assert args["prior_count"] == 9 and args["prior_type"] == "Item"
            self.lists[0] = self.lists[0] | {"name": args["other"]}
            if self.failure == "changed":
                self.lists[0]["content"] = 0
        return self.state


@pytest.fixture
def api():
    client = Catalog()
    tools = {}

    def tool(fn):
        tools[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)

    resource_names.register(tool, client)
    return client, tools


def test_create_global_list(api):
    client, tools = api
    assert tools["create_global_list"]("新清單")["summary"] == EMPTY | {
        "name": "新清單"
    }
    with pytest.raises(BridgeError, match="duplicate_name"):
        tools["create_global_list"]("新清單")
    assert client.writes == ["create_global_list"]


def test_rename_group_on_second_page(api):
    client, tools = api
    reply = tools["rename_group"]("G100", "新群組")
    assert reply["summary"] == {"name": "新群組", "count": 100}
    assert client.history[0][1]["previous"] == {"name": "G100", "count": 100}


def test_rename_global_list_roundtrip(api):
    client, tools = api
    assert tools["rename_global_list"]("貨物", "貨物一")["summary"]["content"] == 9
    assert tools["rename_global_list"]("貨物一", "貨物")["previous_name"] == "貨物一"
    assert len(client.writes) == 2


def test_duplicate_ambiguous_and_nonliteral_names(api):
    client, tools = api
    client.groups.append(client.groups[-1])
    with pytest.raises(BridgeError, match="ambiguous_name"):
        tools["rename_group"]("G100", "新群組")
    with pytest.raises(BridgeError, match="duplicate_name"):
        tools["rename_group"]("G10", "G100")
    with pytest.raises(BridgeError, match="not_found"):
        tools["rename_global_list"]("不存在", "清單")
    with pytest.raises(ValueError):
        tools["rename_group"]("G1", "a/b")
    assert not client.history and not client.writes


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("running", True, "simulation_running"),
        ("time", 1, "reset_required"),
        ("version", 4, "needs_new_bridge"),
        ("explicit", False, "connect_required"),
    ],
)
def test_invalid_state(api, field, value, code):
    client, tools = api
    if field in client.state:
        client.state[field] = value
    else:
        setattr(client, field, value)
    with pytest.raises(BridgeError, match=code):
        tools["create_global_list"]("新清單")
    assert not client.writes


@pytest.mark.parametrize(
    ("failure", "code"), [("timeout", "timeout"), ("changed", "verification_failed")]
)
def test_errors_keep_history_without_retry(api, failure, code):
    client, tools = api
    client.failure = failure
    with pytest.raises(BridgeError) as exc:
        tools["rename_global_list"]("貨物", "貨物一")
    assert exc.value.code == code
    assert exc.value.details["history"] == "record"
    assert client.writes == ["rename_global_list"]
