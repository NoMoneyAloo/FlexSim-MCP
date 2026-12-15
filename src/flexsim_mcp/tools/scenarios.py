"""Bounded recipes. All executable model logic lives in the packaged bridge."""

import math
from collections import defaultdict
from statistics import fmean
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..client import verify
from ..protocol import BridgeError
from ..validation import check_name


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    station: Annotated[int, Field(strict=True, ge=1, le=8)]
    seconds: Annotated[float, Field(strict=True, gt=0, le=1e8, allow_inf_nan=False)]


class Product(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product: Annotated[str, Field(min_length=1, max_length=48)]
    quantity: Annotated[int, Field(strict=True, ge=1, le=66)]
    route: Annotated[list[Operation], Field(min_length=1, max_length=10)]
    validate_product = field_validator("product")(check_name)


def abc():
    return [
        Product(
            product=p,
            quantity=n,
            route=[Operation(station=s, seconds=t) for s, t in path],
        )
        for p, n, path in [
            ("A", 5, [(1, 10), (2, 10), (3, 10)]),
            ("B", 10, [(2, 15), (3, 20), (4, 25), (1, 20)]),
            ("C", 5, [(4, 15), (2, 15), (1, 25)]),
        ]
    ]


def plan(products):
    if not products or len({p.product for p in products}) != len(products):
        raise ValueError("Use at least one product and unique product names")
    width = 1 + 2 * max(len(p.route) for p in products)
    if sum(p.quantity for p in products) * max(6, width) > 400:
        raise ValueError(
            "The route and statistics tables are limited to 400 cells each"
        )
    schedule = []
    routes = []
    stations = 0
    for p in products:
        schedule.append([0, p.product, p.quantity])
        row = [p.product]
        for step in p.route:
            stations = max(step.station, stations)
            row.extend([step.station, step.seconds])
        row.extend([0] * (width - len(row)))
        routes.extend([row] * p.quantity)
    return {
        "schedule": schedule,
        "routes": routes,
        "width": width,
        "stations": stations,
    }


def verify_layout(rows, n):
    flow = "Flow Control"
    expected = {"Source1": ("Source", [flow]), "Sink1": ("Sink", [])}
    buffers = []
    for i in range(1, n + 1):
        buf, ws = f"Buffer{i}", f"Workstation{i}"
        buffers.append(buf)
        expected[buf] = ("Queue", [ws])
        expected[ws] = ("Processor", [flow])
    expected[flow] = ("Queue", buffers + ["Sink1"])
    verify(
        {row["name"]: (row["type"], [p[1] for p in row["outputs"]]) for row in rows}
        == expected
    )
    verify(len(rows) == len(expected))
    return sum(len(row["outputs"]) for row in rows)


def cycle_report(stats, routes, events):
    counts = {r["name"]: r for r in stats["objects"]}
    n = len(routes)
    arrived = counts.get("Sink1", {}).get("input")
    if (
        stats["running"]
        or not n
        or arrived != n
        or counts.get("Source1", {}).get("output") != n
    ):
        raise BridgeError("batch_incomplete", expected=n, arrived=arrived)
    verify(stats["seconds_per_unit"] == 1 and stats["warmup"] == 0 and len(events) == n)
    groups = defaultdict(list)
    jobs = []
    processing = defaultdict(list)
    for i, (route, row) in enumerate(zip(routes, events), 1):
        verify(len(row) == 6 and len(route) >= 3 and len(route) % 2 == 1)
        job, product, start, end, elapsed, steps = row
        path = [(s, t) for s, t in zip(route[1::2], route[2::2]) if s]
        verify(job == i and product == route[0] and steps == len(path) and steps > 0)
        verify(
            0 <= start <= end <= stats["time"] + 1e-7
            and math.isclose(end - start, elapsed, abs_tol=1e-7)
        )
        verify(elapsed + 1e-6 >= sum(t for _, t in path))
        for station, seconds in path:
            processing[int(station)].append(seconds)
        jobs.append(
            {
                "id": job,
                "product": product,
                "source_exit": start,
                "sink_entry": end,
                "cycle_time": elapsed,
                "operations": steps,
            }
        )
        groups[product].append(elapsed)
    actual = {}
    for station, times in processing.items():
        ws = counts.get(f"Workstation{station}", {})
        buf = counts.get(f"Buffer{station}", {})
        verify(all(r.get("input") == r.get("output") == len(times) for r in [ws, buf]))
        actual[station] = ws["states"]["processing"]
        verify(math.isclose(actual[station], sum(times), abs_tol=1e-6))
    flow = counts.get("Flow Control", {})
    verify(
        flow.get("input")
        == flow.get("output")
        == n + sum(map(len, processing.values()))
    )
    return {
        "unit": "second",
        "jobs": jobs,
        "means": {k: fmean(v) for k, v in groups.items()},
        "overall_mean": fmean(row["cycle_time"] for row in jobs),
        "last_entry": max(j["sink_entry"] for j in jobs),
        "station_processing": actual,
        "flow_visits": flow["input"],
        "model_id": stats["model_id"],
    }


def register(tool, client):
    @tool
    def flexsim_create_job_shop(
        products: Annotated[list[Product], Field(min_length=1, max_length=32)]
        | None = None,
    ) -> dict:
        """Build a time-zero batch, Flow Control, buffers, processors and event log in an empty seconds model. Omit products for the 20-job ABC benchmark. Does not run."""
        data = plan(abc() if products is None else products)
        built = client.request("job_shop", **data)
        n = data["stations"]
        verify(
            built["listeners"] == [1, 1]
            and built["ports"] == [n + 1, n + 1]
            and built["schedule"] == data["schedule"]
        )
        rows = client.request("list")["objects"]
        links = verify_layout(rows, n)
        table = client.request("read_table", name="MCP_Route")
        verify(table["values"] == data["routes"])
        return {
            "objects": len(rows),
            "flow_links": links,
            "schedule": built["schedule"],
            "stations": n,
            "jobs": len(data["routes"]),
            "tables": ["MCP_Route", "CycleStats"],
            "run_required": True,
        }

    @tool
    def flexsim_get_cycle_times() -> dict:
        """Verify a finished job shop batch against live counters and measured processing times. Report Source exit to Sink entry, including queues."""
        src = client.object("Source1")
        dst = client.object("Sink1")
        if not src["labels"].get("MCP_SourceExit") or not dst["labels"].get(
            "MCP_SinkEntry"
        ):
            raise BridgeError("not_job_shop")
        arrival = client.request("get_schedule", name="Source1")
        routes = client.request("read_table", name="MCP_Route")
        verify(arrival["mode"] == 2 and not arrival["repeat"])
        verify(
            all(
                len(r) == 3 and r[0] == 0 and 0 < r[2] <= 66 and int(r[2]) == r[2]
                for r in arrival["schedule"]
            )
        )
        verify(
            [r[1] for r in arrival["schedule"] for _ in range(int(r[2]))]
            == [r[0] for r in routes["values"]]
        )
        events = client.request("read_table", name="CycleStats")
        stats = client.request("stats")
        if (
            routes["running"]
            or events["running"]
            or routes["time"] != stats["time"]
            or events["time"] != stats["time"]
        ):
            raise BridgeError("batch_incomplete")
        return cycle_report(stats, routes["values"], events["values"])

    @tool
    def flexsim_create_agv_grid() -> dict:
        """Build a 5 by 4 bidirectional network, 20 queues, one AGV task executer and a closed pickup/unload tour. Requires an empty seconds model. Reset before running."""
        data = client.request("agv_grid")
        verify(
            data["recorders"] == 20
            and data["binding"] == 1
            and data["points"] == 20
            and data["roads"] == 31
        )
        rows = client.request("list")["objects"]
        counts = {
            kind: sum(r["type"] == kind for r in rows)
            for kind in (
                "StraightPath",
                "ControlPoint",
                "Queue",
                "TaskExecuter",
                "Source",
            )
        }
        verify(list(counts.values()) == [31, 20, 20, 1, 1], actual=counts)
        return {"classes": counts, "reset_required": True, "run_required": True}

    @tool
    def flexsim_get_agv_grid() -> dict:
        """Inspect 20 station links, directed reachability, actual queue and vehicle input/output/content, current point and speed. Call after reset or run."""
        data = client.request("agv_status")
        stops = data["unload_stops"]
        verified_stops = len(stops) == 20 and all(
            name == f"Station{i + 1}"
            and point == f"Grid{i % 5 + 1}_{i // 5 + 1}"
            and speed == 0
            and isinstance(at, (float, int))
            and 0 < at <= data["time"]
            for i, (name, point, speed, at) in enumerate(stops)
        )
        if verified_stops:
            order = [
                2,
                3,
                4,
                5,
                10,
                9,
                8,
                7,
                12,
                13,
                14,
                15,
                20,
                19,
                18,
                17,
                16,
                11,
                6,
                1,
            ]
            times = [stops[i - 1][3] for i in order]
            verified_stops = all(
                b - a >= 3 - 1e-7 for a, b in zip(times, times[1:] + [data["time"]])
            )
        complete = (
            verified_stops
            and data["directed_neighbors"] == 62
            and data["pending_events"] == 0
            and not data["running"]
            and data["links"] == 20
            and data["routes"] == 380
            and data["two_way_paths"] == 31
            and data["stations"] == [[2, 1, 1]] + [[1, 1, 0]] * 19
            and data["vehicle"] == [20, 20, 0]
            and data["park"] == "Grid1_1"
            and data["speed"] == 0
        )
        return data | {
            "complete": complete,
            "stops_verified": verified_stops,
            "stop_columns": ["station", "point", "speed", "time"],
            "counter_order": ["input", "output", "content"],
        }
