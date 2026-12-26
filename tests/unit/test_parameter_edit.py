from copy import deepcopy

import pytest
from pydantic import ValidationError, validate_call

from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import parameter_edit


class Client:
    explicit = True
    version = 5
    running = False
    time = 0
    failure = None

    def __init__(self):
        self.parameter = {
            "table": "參數",
            "name": "件數",
            "rank": 1,
            "status": "ok",
            "type_code": 2,
            "lower_bound": 0,
            "upper_bound": 8,
            "value": 3,
        }
        self.calls = []

    def request(self, op, **args):
        self.calls.append(op)
        assert args["name"] == "參數" and args["key"] == "件數"
        assert args["limit"] == 1 and args["offset"] == 0
        if op == "inspect_parameters":
            return {
                "model_id": "test:1",
                "total": 1,
                "items": [deepcopy(self.parameter)],
                "running": self.running,
                "time": self.time,
            }
        assert op == "set_model_parameter"
        assert args["type_code"] == self.parameter["type_code"]
        assert args["expected_value"] == self.parameter["value"]
        assert type(args["value"]) in (float, int)
        if self.failure == "ignored":
            return {"model_id": "test:1"}
        if self.failure:
            raise BridgeError(self.failure)
        self.parameter["value"] = args["value"]
        return {"model_id": "test:1"}

    def before(self, action, row):
        self.calls.append("history")
        assert action == "set_model_parameter" and row == self.parameter
        return "record.json"


@pytest.fixture
def api():
    client = Client()
    tools = {}

    def tool(fn):
        tools[fn.__name__] = validate_call(fn)

    parameter_edit.register(tool, client)
    return client, tools["flexsim_set_model_parameter"]


@pytest.mark.parametrize("kind,old,new", [(1, 0.2, 0.5), (2, 3, 8), (4, 0, True)])
def test_edit_records_prior_then_reads_back(api, kind, old, new):
    client, edit = api
    client.parameter.update(type_code=kind, value=old)
    if kind == 4:
        del client.parameter["lower_bound"], client.parameter["upper_bound"]
    result = edit("參數", "件數", new, old)
    assert client.calls == [
        "inspect_parameters",
        "history",
        "set_model_parameter",
        "inspect_parameters",
    ]
    assert result["parameter"]["value"] == new
    assert result["history"] == "record.json" and result["previous_value"] == old
    with pytest.raises(BridgeError) as replay:
        edit("參數", "件數", new, old)
    assert replay.value.code == "parameter_changed"
    assert client.calls.count("set_model_parameter") == 1
    assert result["verified"] is True


@pytest.mark.parametrize(
    "kind,value",
    [(1, True), (1, -1), (2, 9), (2, 1.5), (4, 2)],
)
def test_invalid_value_never_reaches_writer(api, kind, value):
    client, edit = api
    client.parameter.update(type_code=kind, value=1)
    with pytest.raises(ValueError):
        edit("參數", "件數", value, 1)
    assert client.calls == ["inspect_parameters"]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), "2", "1+2"])
def test_invalid_input_rejected_before_ipc(api, value):
    client, edit = api
    with pytest.raises(ValidationError):
        edit("參數", "件數", value, 3)
    assert not client.calls


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("explicit", False, "connect_required"),
        ("version", 4, "needs_new_bridge"),
        ("running", True, "simulation_running"),
        ("time", 1, "reset_required"),
    ],
)
def test_disallowed_state(api, field, value, code):
    client, edit = api
    setattr(client, field, value)
    with pytest.raises(BridgeError) as exc:
        edit("參數", "件數", 4, 3)
    assert exc.value.code == code
    assert "history" not in client.calls


def test_unsupported_parameter(api):
    client, edit = api
    client.parameter.update(status="unsupported")
    with pytest.raises(BridgeError) as exc:
        edit("參數", "件數", 4, 3)
    assert exc.value.code == "unsupported_parameter"
    assert client.calls == ["inspect_parameters"]


@pytest.mark.parametrize("failure", ["timeout", "parameter_changed", "ignored"])
def test_no_retry_after_interruption_or_readback_mismatch(api, failure):
    client, edit = api
    client.failure = failure
    with pytest.raises(BridgeError) as exc:
        edit("參數", "件數", 4, 3)
    assert exc.value.code == (
        "verification_failed" if failure == "ignored" else failure
    )
    assert client.calls.count("set_model_parameter") == 1
    assert exc.value.details["inspect_before_retry"] is True
    assert exc.value.details["history"] == "record.json"
