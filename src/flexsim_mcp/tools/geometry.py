"""Read native top-level geometry and bound the eight transformed box corners."""

from math import isfinite
from typing import Annotated

from pydantic import Field

from ..client import verify
from ..validation import Name

Offset = Annotated[int, Field(strict=True, ge=0, le=2_147_483_646)]
Limit = Annotated[int, Field(strict=True, ge=1, le=100)]


def _number(value):
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


def _vector(value, *, positive=False):
    return (
        isinstance(value, list)
        and len(value) == 3
        and all(_number(v) and (not positive or v > 0) for v in value)
    )


def _storage(raw):
    if not isinstance(raw, dict) or raw.get("status") != "ok":
        reason = (
            "scan_limit"
            if isinstance(raw, dict) and raw.get("status") == "scan_limit"
            else "missing_storage_data"
        )
        return {"status": "unsupported", "reason": reason}
    required = ("bays", "slots", "storable_slots", "slot_items", "children")
    counts = {key: raw.get(key) for key in (*required, "levels", "slots_per_level")}
    if any(
        not (type(value) is int and value >= 0)
        for key, value in counts.items()
        if key in required or value is not None
    ):
        return {"status": "unsupported", "reason": "invalid_counts"}
    levels, per_level = counts["levels"], counts["slots_per_level"]
    if counts["storable_slots"] > counts["slots"] or (
        levels is not None
        and per_level is not None
        and counts["slots"] != counts["bays"] * levels * per_level
    ):
        return {"status": "unsupported", "reason": "inconsistent_counts"}
    result = {
        **counts,
        "status": "ok",
        "empty": counts["slot_items"] == 0 and counts["children"] == 0,
    }
    if counts["slots"]:
        if not _vector(raw.get("first_slot_size"), positive=True):
            return {"status": "unsupported", "reason": "invalid_slot_size"}
        result["first_slot_size"] = raw["first_slot_size"]
    return result


def _measure(raw, unit):
    verify(isinstance(raw, dict))
    fields = ("name", "type", "path")
    verify(all(isinstance(raw.get(field), str) for field in fields))
    item = {field: raw[field] for field in fields}
    item.update(length_unit=unit, source="Object.size", status="ok")
    if (
        item["type"] == "ControlPoint"
        and _vector(raw.get("size"))
        and raw["size"] == [0, 0, 0]
        and _vector(raw.get("position"))
        and _vector(raw.get("rotation"))
    ):
        # AGV point controls carry an exact pose but have no physical volume.
        return item | {
            "shape": "point",
            "source": "Object.location",
            "position": raw["position"],
            "rotation": raw["rotation"],
            "size": raw["size"],
        }
    if item["type"] in {"Rack", "FloorStorage"}:
        item["storage"] = _storage(raw.get("storage"))
    for field in ("position", "rotation", "size", "center", "bottom_center"):
        if not _vector(raw.get(field), positive=field == "size"):
            item.update(status="unsupported", reason="invalid_" + field)
        else:
            item[field] = raw[field]
    if item["status"] != "ok":
        return item
    corners = raw.get("corners")
    if (
        not isinstance(corners, list)
        or len(corners) != 8
        or not all(map(_vector, corners))
    ):
        return item | {"status": "unsupported", "reason": "invalid_corners"}
    item["origin"] = corners[0]
    lower = list(map(min, zip(*corners)))
    upper = list(map(max, zip(*corners)))
    if any(a >= b for a, b in zip(lower, upper)):
        return item | {"status": "unsupported", "reason": "degenerate_bounds"}
    item["world_bounds"] = {"min": lower, "max": upper}
    return item


def _page(page, offset, limit):
    raw, total = page.get("items"), page.get("total")
    verify(
        type(total) is int
        and total >= 0
        and isinstance(raw, list)
        and len(raw) == min(limit, max(0, total - offset))
    )
    end = offset + len(raw)
    return page | {
        "offset": offset,
        "limit": limit,
        "next_offset": end if end < total else None,
    }


def register(tool, client):
    @tool
    def flexsim_get_storage_contents(
        name: Name, offset: Offset = 0, limit: Limit = 100
    ) -> dict:
        """Page through one Rack or FloorStorage's native slot records. Bay, level, slot and rank are one-based array indices. Only stored records confirm physical presence. Assigned records are reservations. Virtual and unresolved records have no item name. No virtual item is materialized. Scan limit is 200,000 bays, levels, slots and records combined."""
        raw = client.request("storage_contents", name=name, offset=offset, limit=limit)
        page = _page(raw, offset, limit)
        verify(
            page.get("name") == name and page.get("type") in ("Rack", "FloorStorage")
        )
        previous = ()
        items = []
        for record in page["items"]:
            verify(isinstance(record, dict))
            index = tuple(record.get(k) for k in ("bay", "level", "slot", "rank"))
            verify(all(type(i) is int and i > 0 for i in index) and index > previous)
            previous = index
            status = record.get("status")
            if status in ("stored", "assigned"):
                verify(isinstance(record.get("item_name"), str))
            else:
                verify(
                    status in ("virtual", "unresolved")
                    and record.get("item_name") is None
                )
            items.append(record | {"item_name": record.get("item_name")})
        return page | {"items": items}

    @tool
    def flexsim_get_geometry(
        name: Name | None = None, offset: Offset = 0, limit: Limit = 100
    ) -> dict:
        """Read top-level XYZ sizes, positions, rotations and world-axis bounds in model length units. Filter by one exact name or page through all items. Zero-size AGV controls return shape=point without bounds. Bounds enclose the native object box, not travel, clearances or mesh details. Rack and FloorStorage include native slot counts. Check each status and storage.status."""
        raw = client.request("geometry", name=name or "", offset=offset, limit=limit)
        page = _page(raw, offset, limit)
        unit, scale = page.get("length_unit"), page.get("meters_per_unit")
        verify(
            isinstance(unit, str)
            and bool(unit.strip())
            and _number(scale)
            and scale > 0
        )
        items = [_measure(row, unit) for row in page["items"]]
        if name is not None:
            verify(page["total"] == 1 and all(row["name"] == name for row in items))
        return page | {
            "items": items,
            "rotation_unit": "degrees",
            "bounds_source": "Object.getLocation: eight transformed corners",
        }
