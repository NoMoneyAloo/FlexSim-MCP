"""Offline FlexScript contract tests. No model is opened or script evaluated."""

import json
import re
from unittest.mock import Mock

import pytest
from pydantic import validate_call

from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import scripts

GET = "get_script"
PREVIEW = "preview_script"
SET = "set_script"
READ = "read_script"
WRITE = "write_script"
HISTORY_ID = "f" * 32
HISTORY = f"history/{HISTORY_ID}.json"
UPDATE = "// 測試\nreturn 3.5;"
OBJECT = {
    "model_id": "s:1",
    "time": 0,
    "running": 0,
    "name": "加工站",
    "scope": "object",
    "property_name": "ProcessTime",
    "owner_type": "Processor",
    "node_id": 0,
    "expected_name": "",
    "kind": "number",
    "value": 8,
}
FLOW = OBJECT | {
    "scope": "flow",
    "name": "揀貨",
    "property_name": "Code",
    "owner_type": "CustomCode",
    "node_id": 7,
    "expected_name": "準備",
    "kind": "script",
    "value": "return 1;",
}
TRIGGER = OBJECT | {"property_name": "OnEntry", "kind": "missing", "value": None}
REPLY = {"model_id": "s:1"}


def api_client():
    tools = {}
    client = Mock(explicit=True, version=8, generation=1, info={"instance_id": "s"})
    client.before.return_value = HISTORY

    def register(fn):
        tools[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)
        return fn

    scripts.register(register, client)
    return client, tools


@pytest.fixture
def api():
    return api_client()


def target(row):
    args = {"name": row["name"], "property_name": row["property_name"]}
    if row["scope"] == "flow":
        args.update(node_id=row["node_id"], expected_name=row["expected_name"])
    return args


def requests(client):
    return [c.args[0] for c in client.request.call_args_list]


def preview(api, row=OBJECT):
    client, tools = api
    client.request.side_effect = [row.copy(), row | {"valid": 1}]
    result = tools[PREVIEW](**target(row), source=UPDATE)
    assert result["valid"] is True
    ticket = result["preview_id"]
    assert re.fullmatch("[a-f0-9]{32}", ticket)
    assert requests(client) == [READ, PREVIEW]
    client.before.assert_not_called()
    args = client.request.call_args.kwargs
    assert args["value"] == UPDATE and args["ticket"] == ticket
    return ticket


def test_legacy_get_reads_existing_object_property(api):
    client, tools = api
    client.version = 7
    client.object.return_value = {"properties": {"SendToPort": UPDATE}}
    assert tools[GET]("來源", "SendToPort")["source"] == UPDATE
    client.object.assert_called_once_with("來源")
    client.object.return_value = {"properties": {"SendToPort": 1}}
    with pytest.raises(BridgeError):
        tools[GET]("來源", "SendToPort")
    client.request.assert_not_called()


@pytest.mark.parametrize("row", [OBJECT | {"kind": "script", "value": UPDATE}, FLOW])
def test_read_routes_exact_identity_and_text(api, row):
    client, tools = api
    client.request.return_value = row.copy()
    assert tools[GET](**target(row))["source"] == row["value"]
    assert requests(client) == [READ]
    args = client.request.call_args.kwargs
    assert args["name"] == row["name"] and args["key"] == row["property_name"]
    assert args["scope"] == row["scope"] and args["node_id"] == row["node_id"]
    assert args["other"] == row["expected_name"]
    client.before.assert_not_called()


@pytest.mark.parametrize("version,explicit", [(7, True), (8, False)])
def test_preview_requires_live_explicit_bridge_8(api, version, explicit):
    client, tools = api
    client.version, client.explicit = version, explicit
    with pytest.raises(BridgeError):
        tools[PREVIEW](**target(OBJECT), source=UPDATE)
    client.request.assert_not_called()
    client.before.assert_not_called()


@pytest.mark.parametrize(
    "changes",
    [
        {"name": ""},
        {"node_id": 0},
        {"node_id": True},
        {"expected_name": None},
        {"source": None},
        {"source": 23},
    ],
)
def test_invalid_preview_arguments_do_not_contact_bridge(api, changes):
    client, tools = api
    args = target(FLOW) | {"source": UPDATE} | changes
    with pytest.raises((ValueError, BridgeError)):
        tools[PREVIEW](**args)
    client.request.assert_not_called()


@pytest.mark.parametrize("changes", [{"running": 1}, {"time": 1}])
def test_require_stopped_at_zero_before_compile(api, changes):
    client, tools = api
    client.request.side_effect = [OBJECT | changes]
    with pytest.raises(BridgeError):
        tools[PREVIEW](**target(OBJECT), source=UPDATE)
    assert requests(client) == [READ]
    client.before.assert_not_called()


def test_syntax_error_never_issues_a_write_ticket(api):
    client, tools = api
    client.request.side_effect = [FLOW.copy(), FLOW | {"valid": 0}]
    result = tools[PREVIEW](**target(FLOW), source="return ( ;")
    assert result["valid"] is False
    assert not result.get("preview_id")
    assert requests(client) == [READ, PREVIEW]
    client.before.assert_not_called()


@pytest.mark.parametrize("confirm", [False, 1, "true", None])
def test_only_explicit_boolean_true_confirms(api, confirm):
    client, tools = api
    ticket = preview(api)
    with pytest.raises((ValueError, BridgeError)):
        tools[SET](ticket, confirm=confirm)
    assert requests(client) == [READ, PREVIEW]
    client.before.assert_not_called()


def test_preview_belongs_to_one_server(api):
    ticket = preview(api)
    different, other_tools = api_client()
    with pytest.raises(BridgeError):
        other_tools[SET](ticket, confirm=True)
    different.request.assert_not_called()
    different.before.assert_not_called()


def test_expired_preview_fails_before_write(api, monkeypatch):
    client, tools = api
    clock = Mock(return_value=50.0)
    monkeypatch.setattr(scripts.time, "monotonic", clock)
    ticket = preview(api)
    clock.return_value += 601
    with pytest.raises(BridgeError):
        tools[SET](ticket, confirm=True)
    assert requests(client) == [READ, PREVIEW]
    client.before.assert_not_called()


@pytest.mark.parametrize(
    "changes",
    [
        {"value": "return 9;"},
        {"model_id": "s:2"},
        {"running": 1},
        {"time": 1},
    ],
)
def test_stale_preview_refused_before_history_or_write(api, changes):
    client, tools = api
    ticket = preview(api, FLOW)
    client.request.side_effect = [FLOW | changes]
    with pytest.raises(BridgeError):
        tools[SET](ticket, confirm=True)
    assert requests(client) == [READ, PREVIEW, READ]
    client.before.assert_not_called()


@pytest.mark.parametrize("row", [OBJECT, FLOW, TRIGGER])
def test_commit_rereads_records_verifies_and_consumes_preview(api, row):
    client, tools = api
    ticket = preview(api, row)
    after = row | {"kind": "script", "value": UPDATE}
    client.request.side_effect = [row.copy(), REPLY, after]
    result = tools[SET](ticket, confirm=True)
    assert result["verified"] and result["history"] == HISTORY
    assert result["history_id"] == HISTORY_ID
    assert requests(client) == [READ, PREVIEW, READ, WRITE, READ]
    client.before.assert_called_once()
    assert client.before.call_args.args[0] == WRITE
    assert [c[0] for c in client.method_calls][-3:] == ["before", "request", "request"]
    with pytest.raises(BridgeError):
        tools[SET](ticket, confirm=True)
    assert requests(client).count(WRITE) == 1


@pytest.mark.parametrize(
    "responses",
    [
        [BridgeError("timeout")],
        [REPLY, BridgeError("timeout")],
        [REPLY, FLOW | {"value": "return 4;"}],
        [REPLY, FLOW | {"value": UPDATE, "model_id": "s:2"}],
    ],
)
def test_ambiguous_failure_does_not_replay_write(api, responses):
    client, tools = api
    ticket = preview(api, FLOW)
    client.request.side_effect = [FLOW.copy(), *responses]
    with pytest.raises(BridgeError) as caught:
        tools[SET](ticket, confirm=True)
    assert caught.value.details["history_id"] == HISTORY_ID
    assert caught.value.details["inspect_before_retry"]
    with pytest.raises(BridgeError):
        tools[SET](ticket, confirm=True)
    client.before.assert_called_once()
    assert requests(client).count(WRITE) == 1


@pytest.mark.parametrize("offset,count,cursor", [(0, 2, 2), (2, 1, None), (5, 0, None)])
def test_catalog_cursor_and_scope(api, offset, count, cursor):
    client, tools = api
    rows = [
        {"node_id": i + 1, "property_name": "Code"}
        for i in range(offset, offset + count)
    ]
    client.request.return_value = REPLY | {"items": rows, "total": 3}
    page = tools["list_scripts"]("揀貨", scope="flow", offset=offset, limit=2)
    assert page["next_offset"] == cursor and page["scripts"] == rows
    client.request.assert_called_once_with(
        "list_scripts", name="揀貨", scope="flow", offset=offset, limit=2
    )
    client.before.assert_not_called()


@pytest.mark.parametrize("row", [OBJECT, TRIGGER])
def test_numeric_default_and_missing_trigger_are_not_source(api, row):
    client, tools = api
    client.request.return_value = row | {"running": 1, "time": 4}
    result = tools[GET](**target(row))
    assert result["kind"] == row["kind"] and result["value"] == row["value"]
    assert result["source"] is None
    assert requests(client) == [READ]
    client.before.assert_not_called()


@pytest.mark.parametrize(
    "changes",
    [
        {"property_name": "../code"},
        {"property_name": "variables/entrytrigger"},
        {"expected_name": "多出來的活動名"},
        {"source": "x" * 24001},
    ],
)
def test_non_literal_target_or_oversize_source_rejected(api, changes):
    client, tools = api
    args = target(OBJECT) | {"source": UPDATE} | changes
    with pytest.raises(ValueError):
        tools[PREVIEW](**args)
    client.request.assert_not_called()


@pytest.mark.parametrize("source", ["  \t\n", "return 2;\x00", "字" * 6000])
def test_unsafe_or_oversize_input_not_sent_to_compiler(api, source):
    client, tools = api
    client.request.return_value = OBJECT.copy()
    with pytest.raises((ValueError, BridgeError)):
        tools[PREVIEW](**target(OBJECT), source=source)
    assert set(requests(client)) <= {READ}
    client.before.assert_not_called()


@pytest.mark.parametrize(
    "changes",
    [
        {"model_id": "s:2"},
        {"value": "return 5;"},
        {"expected_name": "另一活動"},
        {"owner_type": "Delay"},
        {"node_id": 99},
    ],
)
def test_compile_must_refer_to_the_same_original(api, changes):
    client, tools = api
    client.request.side_effect = [FLOW.copy(), FLOW | changes | {"valid": 1}]
    with pytest.raises(BridgeError):
        tools[PREVIEW](**target(FLOW), source=UPDATE)
    assert requests(client) == [READ, PREVIEW]
    client.before.assert_not_called()


def test_new_preview_supersedes_an_old_one(api):
    client, tools = api
    old = preview(api)
    client.request.reset_mock()
    current = preview(api, FLOW)
    assert old != current
    with pytest.raises(BridgeError):
        tools[SET](old, confirm=True)
    assert requests(client) == [READ, PREVIEW]
    client.before.assert_not_called()


def test_failure_to_record_history_blocks_write(api):
    client, tools = api
    ticket = preview(api)
    client.request.side_effect = [OBJECT.copy()]
    client.before.side_effect = OSError("History unavailable")
    with pytest.raises((OSError, BridgeError)):
        tools[SET](ticket, confirm=True)
    assert requests(client) == [READ, PREVIEW, READ]


RESTORE = "restore_script"
ORIGINAL_ID = "a" * 32


@pytest.fixture
def write_history(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    monkeypatch.setattr(scripts, "RUNTIME", root)
    history = root / "s" / "history"
    history.mkdir(parents=True)

    def write(row, *, before=None, after=None, **overrides):
        old = {key: row[key] for key in ("kind", "value", "owner_type", "model_id")}
        old["toggled"] = row.get("toggled", int(row["kind"] == "script"))
        new = old | {"kind": "script", "value": UPDATE, "toggled": 1}
        record = {
            "action": WRITE,
            "generation": 1,
            "time": 0,
            "previous": {
                "target": {
                    "scope": row["scope"],
                    "name": row["name"],
                    "key": row["property_name"],
                    "node_id": row["node_id"],
                    "other": row["expected_name"],
                },
                "before": old | (before or {}),
                "after": new | (after or {}),
            },
        } | overrides
        file = history / (ORIGINAL_ID + ".json")
        file.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        return row | new

    return write


@pytest.mark.parametrize(
    "row",
    [OBJECT | {"toggled": 0}, OBJECT | {"toggled": 1}, TRIGGER, FLOW | {"toggled": 1}],
)
def test_restore_preflights_exact_original_and_records_inverse(api, write_history, row):
    client, tools = api
    current = write_history(row)
    client.request.side_effect = [current, current | {"valid": 1}, current, REPLY, row]
    result = tools[RESTORE](ORIGINAL_ID, confirm=True)
    assert requests(client) == [READ, PREVIEW, READ, WRITE, READ]
    params = client.request.call_args_list[1].kwargs
    assert params["desired_kind"] == row["kind"]
    assert params["value"] == row["value"]
    assert params["desired_toggle"] == row.get("toggled", 0)
    assert params["ticket"] == client.request.call_args_list[3].kwargs["ticket"]
    assert result["verified"] and result["history_id"] == HISTORY_ID
    assert result["kind"] == row["kind"]
    client.before.assert_called_once()
    inverse = client.before.call_args.args[1]
    assert inverse["before"]["value"] == UPDATE
    assert inverse["after"]["value"] == row["value"]
    assert inverse["after"]["toggled"] == params["desired_toggle"]


@pytest.mark.parametrize("history_id", ["", "../history", "a" * 31, "g" * 32, "b" * 32])
def test_no_path_or_unknown_history_id(api, write_history, history_id):
    client, tools = api
    write_history(OBJECT)
    with pytest.raises((ValueError, BridgeError)):
        tools[RESTORE](history_id, confirm=True)
    client.request.assert_not_called()
    client.before.assert_not_called()


@pytest.mark.parametrize(
    "overrides",
    [
        {"action": "other_edit"},
        {"generation": 2},
        {"before": {"model_id": "other:1"}},
        {"after": {"model_id": "s:2"}},
        {"before": {"owner_type": "Queue"}},
        {"before": {"value": "8"}},
        {"before": {"value": True}},
        {"before": {"kind": "script", "value": 123, "toggled": 1}},
        {"before": {"kind": "script", "value": UPDATE, "toggled": 0}},
        {"before": {"kind": "missing", "value": 3}},
        {"before": {"toggled": 2}},
        {"after": {"toggled": "1"}},
        {"after": {"kind": "script", "value": None}},
    ],
)
def test_invalid_history_record_never_staged(api, write_history, overrides):
    client, tools = api
    current = write_history(OBJECT, **overrides)
    client.request.return_value = current | {"valid": 1}
    with pytest.raises((ValueError, BridgeError)):
        tools[RESTORE](ORIGINAL_ID, confirm=True)
    assert set(requests(client)) <= {READ}
    client.before.assert_not_called()


@pytest.mark.parametrize(
    "changes",
    [
        {"value": "return 15;"},
        {"toggled": 0},
        {"model_id": "s:2"},
        {"owner_type": "Queue"},
    ],
)
def test_restore_refuses_changed_current_field(api, write_history, changes):
    client, tools = api
    current = write_history(OBJECT)
    client.request.side_effect = [current | changes]
    with pytest.raises(BridgeError):
        tools[RESTORE](ORIGINAL_ID, confirm=True)
    assert requests(client) == [READ]
    client.before.assert_not_called()


def test_restore_rechecks_original_after_preview(api, write_history):
    client, tools = api
    current = write_history(FLOW)
    client.request.side_effect = [
        current,
        current | {"valid": 1},
        current | {"value": "return 7;"},
    ]
    with pytest.raises(BridgeError):
        tools[RESTORE](ORIGINAL_ID, confirm=True)
    assert requests(client) == [READ, PREVIEW, READ]
    client.before.assert_not_called()


def test_restore_refuses_failed_compile(api, write_history):
    client, tools = api
    current = write_history(FLOW)
    client.request.side_effect = [current, current | {"valid": 0}]
    with pytest.raises(BridgeError):
        tools[RESTORE](ORIGINAL_ID, confirm=True)
    assert requests(client) == [READ, PREVIEW]
    client.before.assert_not_called()


@pytest.mark.parametrize("old", ["x" * 24001, "字" * 6000])
def test_unrestorable_original_rejected_before_preview(api, old):
    client, tools = api
    client.request.return_value = FLOW | {"value": old, "valid": 1}
    with pytest.raises((BridgeError, ValueError)):
        tools[PREVIEW](**target(FLOW), source=UPDATE)
    assert requests(client) == [READ]
    client.before.assert_not_called()
