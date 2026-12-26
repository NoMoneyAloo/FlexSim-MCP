"""Check staged direct membership edits against the complete, ordered readback."""

import pytest
from pydantic import validate_call

from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import group_edit


class GroupClient:
    explicit = True
    version = 5
    failure = None
    object_count = 1

    def __init__(self):
        self.state = {"model_id": "test:1", "running": False, "time": 0}
        self.paths = [f"MODEL:/車輛{i}" for i in range(1, 151)]
        self.history = []
        self.writes = []

    def before(self, op, previous):
        self.history.append((op, previous))
        return "history-file"

    def request(self, op, **args):
        if op == "status":
            return self.state
        if op == "list":
            name = args["name"]
            row = {"name": name, "type": "Queue", "path": "MODEL:/" + name}
            return self.state | {"total": self.object_count, "objects": [row]}
        assert args["name"] == "車隊"
        if op == "inspect_groups":
            if self.paths is None:
                raise BridgeError("not_found")
            offset = args["offset"]
            rows = [
                {"rank": i + 1, "path": p}
                for i, p in enumerate(
                    self.paths[offset : offset + args["limit"]], offset
                )
            ]
            return self.state | {
                "name": "車隊",
                "total": len(self.paths),
                "items": rows,
            }
        assert self.history[-1][0] == op
        self.writes.append(op)
        if self.failure == "timeout":
            raise BridgeError("timeout")
        if op == "create_group":
            assert self.paths is None
            self.paths = []
        else:
            assert self.paths == args["prior"] and args["member_type"] == "Queue"
            if op == "add_group_member":
                self.paths.append(args["member_path"])
            else:
                assert op == "remove_group_member"
                self.paths.remove(args["member_path"])
            if self.failure == "reordered":
                self.paths.reverse()
        return self.state


@pytest.fixture
def api():
    client = GroupClient()
    tools = {}

    def tool(fn):
        tools[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)

    group_edit.register(tool, client)
    return client, tools


def test_order_and_history_across_pages(api):
    client, tools = api
    original = client.paths.copy()
    removed = tools["remove_group_member"]("車隊", "車輛150")
    assert removed["count"] == 149 and removed["verified"]
    assert client.history[0][1]["paths"] == original
    with pytest.raises(BridgeError, match="member_missing_or_ambiguous"):
        tools["remove_group_member"]("車隊", "車輛150")
    added = tools["add_group_member"]("車隊", "車輛150")
    assert added["count"] == 150 and client.paths == original
    with pytest.raises(BridgeError, match="duplicate_member"):
        tools["add_group_member"]("車隊", "車輛150")
    assert client.writes == ["remove_group_member", "add_group_member"]


def test_create_empty_group_only_once(api):
    client, tools = api
    client.paths = None
    assert tools["create_group"]("車隊")["count"] == 0
    with pytest.raises(BridgeError, match="duplicate_name"):
        tools["create_group"]("車隊")
    assert client.writes == ["create_group"]


@pytest.mark.parametrize(
    ("option", "value", "code"),
    [
        ("time", 1, "reset_required"),
        ("running", True, "simulation_running"),
        ("version", 4, "needs_new_bridge"),
        ("explicit", False, "connect_required"),
        ("object_count", 2, "ambiguous_name"),
        ("object_count", 0, "not_found"),
    ],
)
def test_preconditions_do_not_write(api, option, value, code):
    client, tools = api
    if option in client.state:
        client.state[option] = value
    else:
        setattr(client, option, value)
    with pytest.raises(BridgeError, match=code):
        tools["add_group_member"]("車隊", "新車")
    assert not client.history and not client.writes


@pytest.mark.parametrize(
    ("fault", "code"), [("timeout", "timeout"), ("reordered", "verification_failed")]
)
def test_failure_never_retries(api, fault, code):
    client, tools = api
    client.failure = fault
    with pytest.raises(BridgeError) as exc:
        tools["remove_group_member"]("車隊", "車輛101")
    assert exc.value.code == code and exc.value.details["history"] == "history-file"
    assert exc.value.details["inspect_before_retry"]
    assert client.writes == ["remove_group_member"]


def test_paths_and_special_objects_rejected(api):
    client, tools = api
    for member in ("Tools", "FlexsimModelFloor", "../Vehicle", "x>variables"):
        with pytest.raises(ValueError):
            tools["add_group_member"]("車隊", member)
    assert not client.history and not client.writes
