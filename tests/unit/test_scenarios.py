import math

import pytest
from pydantic import ValidationError

from flexsim_mcp.client import V3_READ, V3_WRITE, Client
from flexsim_mcp.launcher import bridge_source
from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools.scenarios import Operation, Product, abc, cycle_report, plan
from flexsim_mcp.tools.schedules import Arrival, build_schedule


def test_abc_layout():
    config = plan(abc())
    assert config["stations"] == 4 and config["width"] == 9
    assert config["schedule"] == [[0, "A", 5], [0, "B", 10], [0, "C", 5]]
    assert len(config["routes"]) == 20
    assert config["routes"][0] == ["A", 1, 10, 2, 10, 3, 10, 0, 0]
    assert config["routes"][14] == ["B", 2, 15, 3, 20, 4, 25, 1, 20]
    assert config["routes"][19] == ["C", 4, 15, 2, 15, 1, 25, 0, 0]


def test_invalid_plans_and_incomplete_stats():
    with pytest.raises(ValueError):
        plan([abc()[0]] * 2)
    with pytest.raises(ValueError):
        plan([abc()[1].model_copy(update={"quantity": 50})])
    with pytest.raises(BridgeError, match="batch_incomplete"):
        cycle_report({"objects": [], "running": 0}, plan(abc())["routes"], [])
    with pytest.raises(ValidationError):
        Product(
            product="A", quantity=1, route=[{"station": 1, "seconds": 1, "script": "x"}]
        )


@pytest.mark.parametrize(
    "station,seconds",
    [(0, 1), (9, 1), (True, 1), (1, -1), (1, 0), (1, math.inf), (1, "return 1")],
)
def test_operation_bounds(station, seconds):
    with pytest.raises(ValidationError):
        Operation(station=station, seconds=seconds)


@pytest.mark.parametrize("value", [-1, math.nan, math.inf, "0", False])
def test_native_schedule_rejects_time(value):
    with pytest.raises(ValidationError):
        Arrival(time=value, product="A", quantity=1)


def test_native_schedule():
    a = Arrival(time=0, product="甲", quantity=5)
    b = Arrival(time=2.5, product="乙", quantity=10000)
    assert build_schedule([a, a]) == [[0, "甲", 5], [0, "甲", 5]]
    with pytest.raises(ValueError, match="nondecreasing"):
        build_schedule([b, a])
    with pytest.raises(ValueError, match="10000"):
        build_schedule([a, b])


def test_old_bridge_refuses_all_new_operations_before_exchange():
    client = Client()
    client.info = {"instance_id": "old"}
    client.explicit = True
    client.version = 2
    code = bridge_source("worker.fs")
    for op in V3_READ | V3_WRITE:
        with pytest.raises(BridgeError) as failure:
            client.request(op)
        assert failure.value.code == "needs_new_bridge"
        assert f'op=="{op}"' in code


def test_stop_and_timestamp_guards():
    code = bridge_source("worker.fs")
    assert "eventqty()!=0" in code
    assert "MCP_AtTime" in code and "TaskExecuter.ZeroEndSpeed" in code
    assert "logTable[id][2]=item.name" in code
    assert "views().subnodes.assert" not in code
    assert 'req["script"]' not in code
