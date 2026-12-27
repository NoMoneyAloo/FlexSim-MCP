"""Batch placement at a normalized bottom center. No code or tree paths as inputs."""

from math import isclose
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..client import verify
from ..protocol import BridgeError
from ..validation import Name, check_name

Axis = Annotated[float, Field(strict=True, allow_inf_nan=False, ge=-100000, le=100000)]
Dimension = Annotated[float, Field(strict=True, gt=0, le=10000)]
Channel = Annotated[float, Field(strict=True, ge=0, le=1)]
Point = tuple[Axis, Axis, Axis]
Kinds = Literal[
    "Rack",
    "Elevator",
    "FloorStorage",
    "TaskExecuter",
    "BasicFR",
    "VisualTool",
    "BasicTE",
]


class StorageGrid(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bays: Annotated[int, Field(strict=True, ge=1, le=100)]
    levels: Annotated[int, Field(strict=True, ge=1, le=50)]
    bay_size: Dimension
    level_size: Dimension
    depth: Dimension | None = None
    slots_per_bay: Annotated[int, Field(strict=True, ge=1, le=20)] | None = None
    confirm_empty_regrid: Annotated[bool, Field(strict=True)]


class Placement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    object_type: Kinds
    bottom_center: Point
    size: tuple[Dimension, Dimension, Dimension] | None = None
    storage: StorageGrid | None = None
    rgb: tuple[Channel, Channel, Channel] | None = None
    validate_name = field_validator("name")(check_name)


class Segment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    start: Point
    end: Point
    validate_name = field_validator("name")(check_name)


def _same(a, b, tol=0.0001):
    return (
        isinstance(a, (list, tuple))
        and len(a) == 3
        and all(
            type(x) in (int, float) and isclose(x, y, abs_tol=tol)
            for x, y in zip(a, b, strict=True)
        )
    )


def _names(items):
    names = [item.name for item in items]
    if not 1 <= len(names) <= 32 or len(set(names)) != len(names):
        raise ValueError("Provide 1 to 32 distinct top-level names.")
    return names


def _require(client):
    if not client.explicit:
        raise BridgeError("connect_required")
    if client.version < 10:
        raise BridgeError("needs_new_bridge")
    state = client.request("status")
    if state["running"]:
        raise BridgeError("simulation_running")
    if state["time"] != 0:
        raise BridgeError("reset_required")
    return state["model_id"]


def register(tool, client):
    def read(names):
        result = client.request("layout_read", names=names)
        verify([r["name"] for r in result["items"]] == names)
        return result

    @tool
    def flexsim_get_layout(
        names: Annotated[list[Name], Field(min_length=1, max_length=32)],
    ) -> dict:
        """Read selected top-level placements by unique literal names. Includes the normalized bottom center, dimensions, RGB and reset state, or straight path endpoints and two-way flag."""
        if len(set(names)) != len(names):
            raise ValueError("Duplicate name.")
        return read([check_name(name) for name in names])

    def commit(op, model_id, previous, items):
        names = _names(items)
        history = client.before(op, previous)
        try:
            reply = client.request(
                op,
                items=[
                    item.model_dump(mode="json", exclude_none=True) for item in items
                ],
            )
            current = read(names)
            verify(reply["model_id"] == model_id == current["model_id"])
            for spec, row in zip(items, current["items"], strict=True):
                if isinstance(spec, Segment):
                    verify(
                        row["type"] == "StraightPath"
                        and row["two_way"] == 1
                        and _same(row["start"], spec.start)
                        and _same(row["end"], spec.end),
                        actual=row,
                    )
                else:
                    verify(
                        row["type"] == spec.object_type
                        and _same(row["bottom_center"], spec.bottom_center)
                        and row["reset"] == 1
                        and (not spec.size or _same(row["size"], spec.size))
                        and (not spec.rgb or _same(row["rgb"], spec.rgb, 0.005)),
                        actual=row,
                    )
                    if spec.storage:
                        g = spec.storage
                        values = row.get("grid", [])
                        verify(
                            len(values) == 5
                            and values[:3] == [g.bays, g.levels, g.slots_per_bay or 1]
                            and (
                                g.depth is None
                                or _same(
                                    row["size"],
                                    [
                                        g.bays * g.bay_size,
                                        g.depth,
                                        g.levels * g.level_size,
                                    ],
                                )
                            )
                            and isclose(values[3], g.bay_size, abs_tol=1e-5)
                            and isclose(values[4], g.level_size, abs_tol=1e-5),
                            actual=row,
                        )
        except BridgeError as exc:
            exc.details.update(history=history, inspect_before_retry=True)
            raise
        return {
            "verified": True,
            "model_id": model_id,
            "history": history,
            "items": current["items"],
        }

    @tool
    def flexsim_configure_layout(
        items: Annotated[list[Placement], Field(min_length=1, max_length=32)],
    ) -> dict:
        """At stopped time zero place existing objects by world bottom_center, optionally set size and RGB (0..1), and set reset positions. For empty Rack/FloorStorage only use storage to replace the grid with uniform bays and levels, one slot per level by default. Bridge 11 permits Rack depth and slots_per_bay (divide each bay width along X). Requires confirm_empty_regrid=true and may discard slot settings. Non-atomic. Use a copy. Read back before any retry."""
        for spec in items:
            storage_kind = spec.object_type in ("Rack", "FloorStorage")
            if (spec.storage and not storage_kind) or (storage_kind and spec.size):
                raise ValueError(
                    "Rack/FloorStorage use storage instead of size. Only uniform empty grids may be rebuilt."
                )
            if spec.storage and (
                spec.storage.depth is not None or spec.storage.slots_per_bay is not None
            ):
                if spec.object_type != "Rack":
                    raise ValueError("Only Rack supports depth or slots_per_bay.")
                if client.version < 11:
                    raise BridgeError("needs_new_bridge")
            if spec.storage and (
                not spec.storage.confirm_empty_regrid
                or spec.storage.bays
                * spec.storage.levels
                * (spec.storage.slots_per_bay or 1)
                > 1000
            ):
                raise ValueError(
                    "Regridding requires explicit confirmation and at most 1000 cells."
                )
        model_id = _require(client)
        rows = read(_names(items))
        verify(rows["model_id"] == model_id)
        if any(
            r["type"] != s.object_type
            for r, s in zip(rows["items"], items, strict=True)
        ):
            raise BridgeError("object_changed")
        return commit("layout_set", model_id, rows, items)

    @tool
    def flexsim_create_guideways(
        segments: Annotated[list[Segment], Field(min_length=1, max_length=32)],
    ) -> dict:
        """Create up to 32 named horizontal axis-aligned two-way AGV straight paths by XYZ endpoints. No vehicle assignment. Non-atomic, stopped time zero only. Verify existing paths first."""
        model_id = _require(client)
        _names(segments)
        for seg in segments:
            x, y, z = seg.start
            a, b, c = seg.end
            if z != c or (x == a) == (y == b) or max(abs(x - a), abs(y - b)) < 0.1:
                raise ValueError(
                    "Each segment must be horizontal, axis-aligned and at least 0.1 long."
                )
        return commit(
            "guideway_create", model_id, {"new_names": _names(segments)}, segments
        )
