"""Offline arithmetic and pagination tests. No FlexSim or MCP connection is opened here."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError, validate_call

from flexsim_mcp.tools import statistics


class StatsFixture:
    def __init__(self):
        self.time = 10
        self.running = False
        self.rows = [
            {"name": "A", "type": "Source", "content": 9, "average_content": 2},
            {
                "name": "等候 區",
                "type": "Queue",
                "content": 3,
                "average_content": 2.5,
                "average_staytime": 3,
                "staytime_count": 6,
            },
            {
                "name": "P1",
                "type": "Processor",
                "content": 1,
                "average_content": 1,
                "states": {"processing": 4, "setup": 1, "blocked": 3},
                "age": 8,
                "last_reset": 2,
            },
            {
                "name": "P2",
                "type": "Processor",
                "content": 0,
                "average_content": 0.8,
                "states": {"processing": 6, "idle": 2},
                "age": 8,
                "last_reset": 2,
            },
            {"name": "B", "type": "Sink", "input": 12},
        ]

    def request(self, operation, *, name, offset, limit):
        assert operation == "stats"
        selected = [r for r in self.rows if not name or r["name"] == name]
        return {
            "time": self.time,
            "unit": "minute",
            "seconds_per_unit": 60,
            "warmup": 2,
            "running": self.running,
            "statistical_time": self.time - 2,
            "total": len(selected),
            "objects": selected[offset : offset + limit],
        }


@pytest.fixture
def api():
    bridge = StatsFixture()
    tools = {}

    def capture(function):
        tools[function.__name__.removeprefix("flexsim_")] = validate_call(function)
        return function

    statistics.register(capture, bridge)
    return bridge, tools


def test_statistics_window_and_conversions(api):
    _, tools = api
    raw = tools["get_statistics"](limit=2)
    assert raw["phase"] == "post_warmup"
    assert raw["next_offset"] == 2
    assert tools["get_object_statistics"]("等候 區")["object"]["content"] == 3
    rate = tools["get_throughput"]()
    assert rate["total_input"] == 12
    assert rate["items_per_hour"] == 90
    assert rate["sinks"][0]["duration"] == 8
    assert tools["get_utilization"]("P1")["processors"][0]["processing_utilization"] == 0.5
    assert tools["get_state_statistics"]("P1")["processors"][0]["states"]["blocked"] == 3
    assert tools["get_average_staytime"]("等候 區")["objects"][0]["staytime_count"] == 6
    assert tools["analyze_bottleneck"]()["candidates"] == ["P2"]


def test_wip_distinguishes_means_from_instantaneous_counts(api):
    bridge, tools = api
    wip = tools["get_wip"]()
    assert wip["current_wip"] == 4
    assert wip["average_wip"] == pytest.approx(4.3)
    bridge.rows[2]["last_reset"] = 4
    assert tools["get_wip"]()["average_wip"] is None
    bridge.rows[1].pop("content")
    assert tools["get_wip"]()["current_wip"] is None


def test_zeros_are_not_substitutes_for_missing_observations(api):
    bridge, tools = api
    bridge.rows[2]["age"] = 0
    bridge.rows[3]["states"] = {}
    bridge.rows[1]["staytime_count"] = 0
    bridge.rows[4]["input"] = 0
    assert tools["get_throughput"]()["items_per_hour"] == 0
    bridge.rows[4]["age"] = 0
    assert tools["get_throughput"]()["items_per_hour"] is None
    assert tools["get_average_staytime"]("等候 區")["objects"][0]["average_staytime"] is None
    assert all(p["processing_utilization"] is None for p in tools["get_utilization"]()["processors"])
    assert tools["analyze_bottleneck"]()["candidates"] == []
    bridge.rows = []
    assert tools["get_throughput"]()["total_input"] is None
    assert tools["get_wip"]()["current_wip"] is None


def test_ties_and_warmup(api):
    bridge, tools = api
    bridge.rows[2]["states"]["processing"] = 6
    assert tools["analyze_bottleneck"]()["candidates"] == ["P1", "P2"]
    bridge.time = 1
    result = tools["analyze_bottleneck"]()
    assert result["phase"] == "warmup"
    assert result["candidates"] == []


def test_reject_bad_filters_and_invalid_limits(api):
    _, tools = api
    with pytest.raises(ValidationError):
        tools["get_statistics"](limit=101)
    with pytest.raises(ValidationError):
        tools["get_statistics"](offset=-1)
    with pytest.raises(ValueError):
        tools["get_object_statistics"]("missing")
    with pytest.raises(ValueError):
        tools["get_throughput"]("P1")
    with pytest.raises(ValueError):
        tools["get_utilization"]("B")


def test_large_snapshot_requires_stable_statistics(api, monkeypatch):
    bridge, tools = api
    bridge.rows += [{"name": f"extra{i}", "type": "Queue", "content": 1} for i in range(200)]
    assert tools["get_wip"]()["current_wip"] == 204
    bridge.running = True
    with pytest.raises(ValueError, match="Pause"):
        tools["get_wip"]()
    bridge.running = False
    original = bridge.request

    def changed(*args, **kwargs):
        bridge.time += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(bridge, "request", changed)
    with pytest.raises(ValueError, match="changed"):
        tools["get_wip"]()


def test_export_never_overwrites(api, monkeypatch, tmp_path):
    _, tools = api
    project = tmp_path / "專案 目錄"
    monkeypatch.setattr(statistics, "_PROJECT", project.resolve())
    first = Path(tools["export_statistics"]()["path"])
    second = Path(tools["export_statistics"]()["path"])
    assert first != second
    assert first.parent == project.resolve() / "logs" / "exports"
    assert json.loads(first.read_text(encoding="utf-8"))["objects"][1]["name"] == "等候 區"
