import json
import math
import os
import time
from uuid import uuid4

import pytest
from pydantic import ValidationError

import flexsim_mcp.client as adapter
import flexsim_mcp.protocol as wire
from flexsim_mcp.validation import ObjectSpec, check_name, numeric_property


@pytest.mark.parametrize("name", ["", "Tools", "../queue", "folder/queue", "a>b", "?a", "abc ", "a\nb"])
def test_reject_non_literal_name(name):
    with pytest.raises(ValueError):
        check_name(name)


def test_utf8_and_nonfinite():
    assert ObjectSpec(name="待加工 甲", object_type="Queue").name == "待加工 甲"
    with pytest.raises(ValidationError):
        ObjectSpec(name="Q", object_type="Queue", x=math.inf)


@pytest.mark.parametrize(
    "key,value",
    [
        ("ProcessTime", -1),
        ("MaxContent", 0),
        ("MaxContent", 1.5),
        ("TimeZeroArrival", 2),
        ("SendToPort", 2),
        ("InterArrivalTime", 0),
        ("ArrivalStyle", 1),
    ],
)
def test_invalid_value(key, value):
    with pytest.raises(ValueError):
        numeric_property(
            {"type": "Source", "properties": {key: 0}, "outputs": [[1, "S", 1]]}, key, value
        )


def test_binding_and_stale_guard(monkeypatch):
    session = uuid4().hex
    monkeypatch.setattr(
        adapter, "instances", lambda: [{"instance_id": session}, {"instance_id": "second"}]
    )
    calls = []

    def exchange(info, generation, op, params):
        calls.append(op)
        if op == "hello":
            return {
                "path": "test.fsm",
                "session": info["instance_id"],
                "generation": 4,
                "time": 0,
                "running": 0,
            }
        raise wire.BridgeError("model_changed")

    monkeypatch.setattr(adapter, "exchange", exchange)
    client = adapter.Client()
    with pytest.raises(wire.BridgeError) as error:
        client.request("status")
    assert error.value.code == "select_instance"
    client.connect(session)
    with pytest.raises(wire.BridgeError, match="model_changed"):
        client.request("create", name="A")
    with pytest.raises(wire.BridgeError) as failure:
        client.request("create", name="A")
    assert failure.value.code == "connect_required"
    assert calls == ["hello", "create"]
    client.connect(session)
    with pytest.raises(wire.BridgeError):
        client.connect("not-active")
    assert not client.explicit and not client.info


def test_stale_response_and_timeout_no_replay(monkeypatch, tmp_path):
    monkeypatch.setattr(wire, "RUNTIME", tmp_path)
    monkeypatch.setattr(wire, "alive", lambda _: True)
    info = {"instance_id": uuid4().hex}
    d = tmp_path / info["instance_id"]
    d.mkdir()
    (d / "response.json").write_text(json.dumps({"session": info["instance_id"], "id": "stale"}))
    with pytest.raises(wire.BridgeError) as error:
        wire.exchange(info, 1, "create", {"name": "測試"}, timeout=0.15)
    assert error.value.code == "timeout"
    assert (d / "sequence").read_text() == "1" and not (d / "request.json").exists()


def test_process_uncertainty():
    assert not wire.alive({"pid": os.getpid(), "created": time.time() - 1000, "exe": "flexsim.exe"})


def test_production_worker_is_closed_set():
    from flexsim_mcp.launcher import bridge_source

    worker = bridge_source("worker.fs")
    assert "__CREATE_KEYS__" not in worker and "// @operations" not in worker
    for forbidden in (
        "executefsfile(",
        "executefsnode(",
        "cmdexit(",
        "cmdloadbyextension(",
        "cmdnew(",
        "system(",
    ):
        assert forbidden not in worker
    assert "if (seq <= last.value)" in worker and 'err = "model_changed"' in worker
