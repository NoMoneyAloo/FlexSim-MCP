"""Read and interpret current FlexSim tracked variables without running or resetting."""

import json
import math
import time
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from pydantic import Field

_PROJECT = Path(__file__).resolve().parents[3]
_PAGE = 100
Name = Annotated[str, Field(min_length=1, max_length=255)]
FilterName = Annotated[str, Field(max_length=255)]
Offset = Annotated[int, Field(ge=0)]
Limit = Annotated[int, Field(ge=1, le=_PAGE)]


def _number(value):
    return type(value) in (float, int) and math.isfinite(value)


def _positive(value):
    return _number(value) and value > 0


def _sum(rows, key):
    """An empty set or missing observation is different from an observed zero."""
    if not rows or any(not _number(row.get(key)) for row in rows):
        return None
    return sum(row[key] for row in rows)


def _window(snapshot):
    keys = ("time", "unit", "seconds_per_unit", "warmup", "statistical_time", "running")
    result = {key: snapshot.get(key) for key in keys}
    now, warmup = result["time"], result["warmup"]
    phase = None
    if _number(now) and _number(warmup):
        phase = "warmup" if now < warmup else "post_warmup" if warmup else "no_warmup"
    result["phase"] = phase
    return result


def _object(row, window):
    result = dict(row)
    if row.get("staytime_count") == 0:
        result["average_staytime"] = None
    if row.get("type") == "Processor":
        duration = row.get("age")
        processing = (row.get("states") or {}).get("processing")
        result["processing_utilization"] = (
            processing / duration if _positive(duration) and _number(processing) else None
        )
    if row.get("type") == "Sink":
        count = row.get("input")
        duration = row.get("age")
        if duration is None:
            duration = window["statistical_time"]
        scale = window["seconds_per_unit"]
        result["duration"] = duration
        result["items_per_hour"] = (
            count * 3600 / (duration * scale)
            if _number(count) and _positive(duration) and _positive(scale)
            else None
        )
    return result


def _page(client, name="", offset=0, limit=_PAGE):
    raw = client.request("stats", name=name, offset=offset, limit=limit)
    window = _window(raw)
    rows = [_object(row, window) for row in raw["objects"]]
    if name:
        rows = [row for row in rows if row["name"] == name]
        if len(rows) != 1:
            raise ValueError(f"Expected exactly one object named {name!r}, found {len(rows)}")
    total = 1 if name else raw["total"]
    end = offset + len(rows)
    return {
        **window,
        "offset": offset,
        "total": total,
        "next_offset": end if end < total else None,
        "objects": rows,
    }


def _snapshot(client, name=""):
    """Never combine different simulation times or a partial page into an aggregate."""
    deadline = time.monotonic() + 30
    snap = _page(client, name)
    while snap["next_offset"] is not None:
        offset = snap["next_offset"]
        if snap["running"] or not offset or time.monotonic() >= deadline:
            raise ValueError("Pause for a stable snapshot or read pages with flexsim_get_statistics.")
        page = _page(client, offset=offset)
        if not page["objects"] or page["total"] != snap["total"] or _window(page) != _window(snap):
            raise ValueError("Statistics changed during pagination. Read the current model again.")
        snap["objects"].extend(page["objects"])
        snap["next_offset"] = page["next_offset"]
    return snap


def _select(snapshot, kind, name, fields):
    rows = [
        {key: row.get(key) for key in ("name", "type", *fields)}
        for row in snapshot["objects"]
        if kind is None or row.get("type") == kind
    ]
    if name and not rows:
        raise ValueError(f"{name!r} is not a {kind}.")
    return rows


def _processors(snapshot, name=""):
    return _select(
        snapshot,
        "Processor",
        name,
        (
            "input",
            "output",
            "age",
            "last_reset",
            "states",
            "processing_utilization",
        ),
    )


_FORMULAS = {
    "processing_utilization": "states.processing / age (fraction, excludes setup and blocking)",
    "items_per_hour": "Sink input * 3600 / (duration * seconds_per_unit), duration = age or statistical_time",
    "average_content": "FlexSim time-weighted mean content (items)",
    "average_staytime": "FlexSim mean stay of departed items in model time units",
    "states": "Cumulative durations in model units since last_reset, selected states only",
}


def register(tool, client):
    @tool
    def flexsim_get_statistics(offset: Offset = 0, limit: Limit = 100) -> dict:
        """Read one page of live counters, time-weighted content, sampled stays and state durations."""
        return {**_page(client, offset=offset, limit=limit), "definitions": _FORMULAS}

    @tool
    def flexsim_get_object_statistics(name: Name) -> dict:
        """Read measured and derived statistics for one named object in the current model."""
        snap = _page(client, name)
        return {**_window(snap), "object": snap["objects"][0], "definitions": _FORMULAS}

    @tool
    def flexsim_get_throughput(name: FilterName = "") -> dict:
        """Read cumulative Sink input and measured items/hour for one Sink or all Sinks."""
        snap = _snapshot(client, name)
        rows = _select(snap, "Sink", name, ("input", "last_reset", "duration", "items_per_hour"))
        comparable = len({row["duration"] for row in rows}) == 1
        return {
            **_window(snap),
            "sinks": rows,
            "formula": _FORMULAS["items_per_hour"],
            "total_input": _sum(rows, "input") if comparable else None,
            "items_per_hour": _sum(rows, "items_per_hour") if comparable else None,
        }

    @tool
    def flexsim_get_utilization(name: FilterName = "") -> dict:
        """Read processing-only utilization fractions, state durations and denominators by Processor."""
        snap = _snapshot(client, name)
        return {
            **_window(snap),
            "processors": _processors(snap, name),
            "formula": _FORMULAS["processing_utilization"],
        }

    @tool
    def flexsim_get_wip() -> dict:
        """Sum current and time-weighted Queue and Processor content, excluding Sources and Sinks."""
        snap = _snapshot(client)
        rows = [
            row
            for row in _select(snap, None, "", ("content", "average_content", "last_reset"))
            if row["type"] in ("Queue", "Processor")
        ]
        resets = {row["last_reset"] for row in rows if row["last_reset"] is not None}
        return {
            **_window(snap),
            "objects": rows,
            "current_wip": _sum(rows, "content"),
            "average_wip": _sum(rows, "average_content") if len(resets) <= 1 else None,
            "formula": "Sum of content or time-weighted average_content, Queue + Processor only (items)",
        }

    @tool
    def flexsim_get_average_staytime(name: FilterName = "") -> dict:
        """Read mean completed stays and sample counts. Queue stay includes all time until departure."""
        snap = _snapshot(client, name)
        return {
            **_window(snap),
            "definition": _FORMULAS["average_staytime"],
            "objects": _select(snap, None, name, ("average_staytime", "staytime_count")),
        }

    @tool
    def flexsim_get_state_statistics(name: FilterName = "") -> dict:
        """Read selected Processor state durations and ages since statistics were last reset."""
        snap = _snapshot(client, name)
        return {
            **_window(snap),
            "processors": _processors(snap, name),
            "definition": _FORMULAS["states"],
            "formula": _FORMULAS["processing_utilization"],
        }

    @tool
    def flexsim_analyze_bottleneck() -> dict:
        """Screen serial-line bottleneck candidates by processing utilization. Check blocking and queueing."""
        snap = _snapshot(client)
        rows = _processors(snap)
        complete = (
            bool(rows)
            and all(_number(r["processing_utilization"]) for r in rows)
            and len({r["age"] for r in rows}) == 1
            and snap["phase"] != "warmup"
        )
        candidates = []
        if complete:
            peak = max(r["processing_utilization"] for r in rows)
            candidates = [
                r["name"] for r in rows if peak > 0 and math.isclose(r["processing_utilization"], peak)
            ]
        return {
            **_window(snap),
            "candidates": candidates,
            "processors": rows,
            "queues": _select(snap, "Queue", "", ("content", "average_content", "average_staytime")),
            "formula": _FORMULAS["processing_utilization"],
            "interpretation": "Highest processing fraction across matching windows. Confirm with a controlled rerun.",
        }

    @tool
    def flexsim_export_statistics() -> dict:
        """Export a fresh statistics snapshot to a new UTF-8 JSON file under project logs/exports."""
        snap = _snapshot(client)
        output = _PROJECT / "logs" / "exports"
        if not output.resolve().is_relative_to(_PROJECT):
            raise ValueError("Export directory must stay inside the project.")
        output.mkdir(parents=True, exist_ok=True)
        path = output / f"statistics-{uuid4().hex}.json"
        payload = json.dumps(
            {**snap, "definitions": _FORMULAS}, ensure_ascii=False, allow_nan=False, indent=2
        )
        with path.open("x", encoding="utf-8") as stream:
            stream.write(payload)
        return {**_window(snap), "path": str(path), "objects_exported": len(snap["objects"])}
