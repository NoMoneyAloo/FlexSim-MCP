"""Offline contract tests for destructive tools. No real model is opened here."""

import copy

import pytest
from pydantic import ValidationError, validate_call

from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import removal


def _object(name, kind):
    return {
        "name": name,
        "type": kind,
        "path": f"MODEL:/{name}",
        "position": [0, 0, 0],
        "inputs": [],
        "outputs": [],
        "labels": {},
        "properties": {"MaxContent": 1},
    }


class Fixture:
    explicit = True

    def __init__(self):
        self.state = {
            "bridge_version": 3,
            "session": "abc",
            "generation": 1,
            "model_id": "abc:1",
            "path": "空白 測試.fsm",
            "running": 0,
            "time": 0,
        }
        self.objects = [_object("站 甲", "Processor"), _object("備料", "Queue")]
        self.tables = ["工單"]
        self.history = []
        self.mutations = []
        self.failure = None

    def before(self, action, previous):
        self.history.append((action, copy.deepcopy(previous)))
        return "history.json"

    def object(self, name):
        rows = self.request("list", name=name)["objects"]
        if not rows:
            raise BridgeError("not_found")
        return rows[0]

    def request(self, op, name="", **kwargs):
        state = dict(self.state)
        rows = [row for row in self.objects if not name or row["name"] == name]
        if op == "status":
            return state
        if op == "list":
            start = kwargs.get("offset", 0)
            return dict(
                state, total=len(rows), objects=copy.deepcopy(rows[start : start + 1])
            )
        if op == "tables":
            return dict(state, tables=list(self.tables))
        if op == "preview_remove":
            self.ticket = kwargs["ticket"]
            self.scope = (kwargs["key"], name)
            return dict(
                state,
                tables=list(self.tables),
                targets=[
                    [r["name"], r["type"], r["path"], *r["position"]] for r in rows
                ],
            )
        if op == "remove":
            assert kwargs["confirmed"] == 1
            assert kwargs["ticket"] == self.ticket
            assert (kwargs["key"], name) == self.scope
            self.mutations.append((op, name))
            if self.failure == "timeout":
                raise BridgeError("timeout")
            if self.failure == "tables":
                self.tables.clear()
            if self.failure != "ignore":
                self.objects = [row for row in self.objects if row not in rows]
            return dict(state, removed=[r["name"] for r in rows])
        raise AssertionError(op)


@pytest.fixture
def api():
    funcs = {}
    bridge = Fixture()

    def register(fn):
        funcs[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)
        return fn

    removal.register(register, bridge)
    return funcs, bridge


def test_one_preview_one_removal_with_history(api):
    tools, client = api
    preview = tools["preview_removal"]("站 甲")
    assert preview["scope"] == "one" and not client.mutations and not client.history
    assert preview["targets"][0]["name"] == "站 甲"
    assert preview["preserved_tables"] == ["工單"]
    token = preview["confirmation_token"]
    assert token != client.ticket
    result = tools["delete_object"]("站 甲", token, True)
    assert result["verified"] and result["removed"] == ["站 甲"]
    assert client.history[0][1][0]["properties"]["MaxContent"] == 1
    assert client.object("備料")["type"] == "Queue"
    with pytest.raises(BridgeError, match="invalid_confirmation"):
        tools["delete_object"]("站 甲", token, True)
    assert len(client.mutations) == 1


def test_clear_model_pages_and_protected_tables(api):
    tools, client = api
    preview = tools["preview_removal"]()
    assert preview["scope"] == "all" and len(preview["targets"]) == 2
    result = tools["clear_model"](preview["confirmation_token"], True)
    assert not client.objects and result["removed"] == ["站 甲", "備料"]
    assert client.tables == ["工單"] and result["preserved_tables"] == ["工單"]


@pytest.mark.parametrize(
    "mode", ["unsupported", "connected", "duplicate", "reserved", "empty"]
)
def test_unsafe_clear_refused_before_writing(api, mode):
    tools, client = api
    if mode == "unsupported":
        client.objects[1]["type"] = "Operator"
    if mode == "connected":
        client.objects[1]["outputs"] = [[1, "站 甲", 1]]
    if mode == "duplicate":
        client.objects.append(copy.deepcopy(client.objects[1]))
    if mode == "reserved":
        client.objects[1]["name"] = "FlexsimModelFloor"
    if mode == "empty":
        client.objects.clear()
    with pytest.raises((BridgeError, ValueError)):
        tools["preview_removal"]()
    assert not client.mutations and not client.history


@pytest.mark.parametrize(
    "change",
    [
        {"running": 1},
        {"time": 1},
        {"path": "other.fsm"},
        {"session": "elsewhere"},
        {"generation": 2},
        {"bridge_version": 2},
    ],
)
def test_identity_or_simulation_change_no_write(api, change):
    tools, client = api
    token = tools["preview_removal"]()["confirmation_token"]
    client.state.update(change)
    with pytest.raises(BridgeError):
        tools["clear_model"](token, True)
    assert not client.mutations and not client.history


def test_stale_row_and_new_target_abort(api):
    tools, client = api
    token = tools["preview_removal"]("備料")["confirmation_token"]
    client.objects[1]["labels"]["Operation"] = "檢查"
    with pytest.raises(BridgeError, match="removal_changed"):
        tools["delete_object"]("備料", token, True)
    token = tools["preview_removal"]()["confirmation_token"]
    client.objects.append(_object("New", "Source"))
    with pytest.raises(BridgeError, match="removal_changed"):
        tools["clear_model"](token, True)
    assert not client.mutations and not client.history


def test_confirm_must_be_explicit_and_correct_scope(api):
    tools, client = api
    client.explicit = False
    with pytest.raises(BridgeError, match="connect_required"):
        tools["preview_removal"]()
    client.explicit = True
    for invalid in ("Tools", "FlexsimModelFloor", "", "../other"):
        with pytest.raises(ValueError):
            tools["preview_removal"](invalid)
    one = tools["preview_removal"]("站 甲")["confirmation_token"]
    for invalid in ("yes", 1, None):
        with pytest.raises(ValidationError):
            tools["delete_object"]("站 甲", one, invalid)
    with pytest.raises(BridgeError, match="confirmation_required"):
        tools["delete_object"]("站 甲", one, False)
    with pytest.raises(BridgeError, match="invalid_removal_scope"):
        tools["clear_model"](one, True)
    one = tools["preview_removal"]("站 甲")["confirmation_token"]
    with pytest.raises(BridgeError, match="invalid_removal_scope"):
        tools["delete_object"]("備料", one, True)
    all_token = tools["preview_removal"]()["confirmation_token"]
    with pytest.raises(BridgeError, match="invalid_removal_scope"):
        tools["delete_object"]("備料", all_token, True)
    assert not client.mutations


def test_preview_replacement_and_expiration(api, monkeypatch):
    tools, client = api
    first = tools["preview_removal"]()["confirmation_token"]
    second = tools["preview_removal"]()["confirmation_token"]
    with pytest.raises(BridgeError, match="invalid_confirmation"):
        tools["clear_model"](first, True)
    later = removal.time.monotonic() + 121
    monkeypatch.setattr(removal.time, "monotonic", lambda: later)
    with pytest.raises(BridgeError, match="confirmation_expired"):
        tools["clear_model"](second, True)
    assert not client.mutations and not client.history


@pytest.mark.parametrize("mode", ["timeout", "ignore", "tables"])
@pytest.mark.parametrize("name", [None, "站 甲"])
def test_lost_reply_or_readback_failure_consumes_token(api, mode, name):
    tools, client = api
    token = tools["preview_removal"](name)["confirmation_token"]
    client.failure = mode

    def attempt():
        if name:
            return tools["delete_object"](name, token, True)
        return tools["clear_model"](token, True)

    with pytest.raises(BridgeError) as error:
        attempt()
    assert error.value.code == (
        "timeout" if mode == "timeout" else "verification_failed"
    )
    assert error.value.details["history"] == "history.json"
    assert error.value.details["inspect_before_retry"] is True
    with pytest.raises(BridgeError, match="invalid_confirmation"):
        attempt()
    assert len(client.mutations) == len(client.history) == 1
