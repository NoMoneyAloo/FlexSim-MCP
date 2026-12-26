"""Global List edits use a partition count and delete only the expected entry."""

from copy import deepcopy

import pytest
from pydantic import validate_call

from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import list_edit


class ListClient:
    explicit = True
    version = 5
    running = False
    partition_backorders = 0
    failure = None

    def __init__(self):
        self.rows = []
        self.calls = []
        self.history = []
        self.info = {"type": "General", "field_count": 0, "backorders": 0}

    def before(self, op, previous):
        self.history.append((op, previous))
        return "record"

    def request(self, op, **args):
        self.calls.append((op, args))
        state = {"model_id": "session:1", "running": self.running, "time": 5}
        if op == "inspect_lists":
            start = args["offset"]
            items = [row | {"rank": i} for i, row in enumerate(self.rows, start=1)][
                start : start + args["limit"]
            ]
            return state | {
                "total": len(self.rows),
                "items": deepcopy(items),
                "partition_backorders": self.partition_backorders,
                "list": self.info | {"content": 9 + len(self.rows)},
            }
        assert self.history[-1][0] == op
        assert args["expected_total"] == len(self.rows)
        assert args["prior_time"] == 5 and args["prior_content"] == 9 + len(self.rows)
        if self.failure == "timeout":
            raise BridgeError("timeout")
        if args["key"]:
            path = "MODEL:/" + args["key"]
            state["object_path"] = path
            row = {"kind": "node", "name": args["key"], "path": path}
        else:
            row = {"kind": "scalar", "value": args["value"]}
        if op == "push_list_entry":
            self.rows.append(row)
        else:
            assert op == "remove_list_entry"
            assert self.rows.pop(args["rank"] - 1) == row
        result = state | {"total": len(self.rows), "content": 9 + len(self.rows)}
        if self.failure == "corrupt":
            self.rows[-1] = {"kind": "scalar", "value": "unexpected"}
        return result


@pytest.fixture
def api():
    tools = {}
    client = ListClient()

    def tool(fn):
        tools[fn.__name__] = validate_call(fn)

    list_edit.register(tool, client)
    return client, tools["flexsim_push_list_entry"], tools["flexsim_remove_list_entry"]


@pytest.mark.parametrize(
    "partition",
    [
        {},
        {"partition": "3"},
        {"partition": 3},
        {"partition_object": "站台"},
    ],
)
def test_named_object_round_trip_and_replay(api, partition):
    client, push, remove = api
    result = push("Work", 0, object_name="Agent", **partition)
    assert result["verified"] and result["entry"]["path"] == "MODEL:/Agent"
    assert result["total"] == 1 and result["content"] == 10
    assert [op for op, _ in client.calls] == [
        "inspect_lists",
        "push_list_entry",
        "inspect_lists",
    ]
    for _, args in client.calls:
        assert args["other"] == partition.get("partition_object", "")
        assert args["partition"] == partition.get("partition", 0)
    with pytest.raises(BridgeError, match="list_changed"):
        push("Work", 0, object_name="Agent", **partition)
    with pytest.raises(BridgeError, match="list_changed"):
        remove("Work", 1, 1, expected_value="Agent", **partition)
    result = remove("Work", 1, 1, expected_object="Agent", **partition)
    assert result["verified"] and result["total"] == 0
    assert len(client.history) == 2


def test_middle_entry_delete_exact_type_and_rank(api):
    client, push, remove = api
    for i, value in enumerate([0, "1", 1]):
        push("Work", i, value=value)
    with pytest.raises(BridgeError, match="list_changed"):
        remove("Work", 3, 2, expected_value=1)
    with pytest.raises(BridgeError, match="invalid_rank"):
        remove("Work", 3, 4, expected_value=1)
    result = remove("Work", 3, 2, expected_value="1")
    assert result["history"] == "record" and result["entry"]["rank"] == 2
    assert [r["value"] for r in client.rows] == [0, 1]
    assert [r["value"] for r in client.history[-1][1]["items"]] == ["1", 1]


def test_refuse_invalid_arguments_before_io(api):
    client, push, _ = api
    for kwargs in (
        {},
        {"object_name": "bad/name"},
        {"value": 1, "object_name": "Agent"},
        {"value": 1, "partition": 0, "partition_object": "Station"},
        {"value": True},
        {"value": float("inf")},
        {"value": 2**54},
        {"value": "bad\x00text"},
        {"value": []},
    ):
        with pytest.raises(ValueError):
            push("Work", 0, **kwargs)
    assert not client.calls


def test_refuse_unsafe_changes(api):
    client, push, _ = api
    for attr, bad, err in (
        ("explicit", False, "connect_required"),
        ("version", 4, "needs_new_bridge"),
        ("running", True, "simulation_running"),
        ("partition_backorders", 1, "list_has_backorders"),
        ("info", client.info | {"backorders": 1}, "list_has_backorders"),
        ("info", client.info | {"type": "Item"}, "unsupported_list"),
        ("info", client.info | {"field_count": 1}, "unsupported_list"),
    ):
        old = getattr(client, attr)
        setattr(client, attr, bad)
        with pytest.raises(BridgeError, match=err):
            push("Work", 0, value=0)
        setattr(client, attr, old)
    assert not client.history


@pytest.mark.parametrize(
    "failure,code", [("timeout", "timeout"), ("corrupt", "verification_failed")]
)
def test_uncertain_result_has_history_and_no_retry(api, failure, code):
    client, push, _ = api
    client.failure = failure
    with pytest.raises(BridgeError) as e:
        push("Work", 0, value=1)
    assert e.value.code == code
    assert (
        e.value.details["inspect_before_retry"]
        and e.value.details["history"] == "record"
    )
    assert [op for op, _ in client.calls].count("push_list_entry") == 1
