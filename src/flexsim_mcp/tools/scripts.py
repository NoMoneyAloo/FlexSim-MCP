"""Inspect, stage and commit FlexScript changes on an explicitly bound local model."""

import difflib
import hashlib
import json
import math
import re
import time
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, StrictBool, TypeAdapter

from ..client import verify
from ..config import RUNTIME
from ..protocol import BridgeError
from ..validation import Name, Page
from .flow_edit import NodeID
from .inspection import Offset

Handle = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
Source = Annotated[str, Field(max_length=24000, strict=True)]
TTL = 600


def _target(name, property_name, node_id=None, expected_name=None):
    if (node_id is None) != (expected_name is None):
        raise ValueError("A flow requires both node_id and expected_name.")
    if not re.fullmatch("[A-Za-z_][A-Za-z_0-9]{0,127}", property_name):
        raise ValueError("Use an exact property_name from flexsim_list_scripts.")
    return {
        "name": name,
        "scope": "object" if node_id is None else "flow",
        "node_id": node_id or 0,
        "other": expected_name or "",
        "key": property_name,
    }


def _require(client):
    if not client.explicit:
        raise BridgeError("connect_required")
    if client.version < 8:
        raise BridgeError("needs_new_bridge")


def _state(row, target, *, editing=True):
    if editing and row["running"]:
        raise BridgeError("simulation_running")
    if editing and row["time"] != 0:
        raise BridgeError("reset_required")
    verify(
        row["name"] == target["name"]
        and row["property_name"] == target["key"]
        and row["scope"] == target["scope"]
        and row["node_id"] == target["node_id"]
        and row["expected_name"] == target["other"]
    )
    kind, value = row["kind"], row.get("value")
    verify(
        (kind == "script" and isinstance(value, str))
        or (kind == "number" and type(value) in (float, int))
        or (kind == "missing" and value is None)
    )
    return {
        "model_id": row["model_id"],
        "owner_type": row["owner_type"],
        "kind": kind,
        "toggled": row.get("toggled", int(kind == "script")),
        "value": value,
    }


def _valid_backup(state, target, model_id):
    if not isinstance(state, dict) or set(state) != {
        "model_id",
        "owner_type",
        "kind",
        "toggled",
        "value",
    }:
        return False
    if (
        state["model_id"] != model_id
        or not isinstance(state["owner_type"], str)
        or not state["owner_type"]
        or type(state["toggled"]) is not int
        or state["toggled"] not in (0, 1)
    ):
        return False
    kind, value = state["kind"], state["value"]
    if kind == "number":
        return type(value) in (int, float) and math.isfinite(value)
    if kind == "script":
        return state["toggled"] == 1 and isinstance(value, str)
    return (
        kind == "missing"
        and target["scope"] == "object"
        and target["key"].startswith("On")
        and value is None
        and state["toggled"] == 0
    )


def _checked_history(client, history_id):
    if not re.fullmatch("[a-f0-9]{32}", history_id):
        raise BridgeError("invalid_history")
    root = RUNTIME / client.info["instance_id"] / "history"
    file = root / (history_id + ".json")
    try:
        if (
            file.resolve(strict=True) != file
            or not file.is_file()
            or file.stat().st_size > 512000
        ):
            raise BridgeError("invalid_history")
        record = json.loads(file.read_text(encoding="utf-8"))
        entry = record["previous"]
        target = entry["target"]
        model_id = f"{client.info['instance_id']}:{client.generation}"
        if (
            record["action"] != "write_script"
            or record["generation"] != client.generation
            or target
            != _target(
                TypeAdapter(Name).validate_python(target["name"]),
                TypeAdapter(Name).validate_python(target["key"]),
                TypeAdapter(NodeID).validate_python(target["node_id"])
                if target["scope"] == "flow"
                else None,
                TypeAdapter(Name).validate_python(target["other"])
                if target["scope"] == "flow"
                else None,
            )
            or type(target["node_id"]) is not int
            or not _valid_backup(entry["before"], target, model_id)
            or not _valid_backup(entry["after"], target, model_id)
            or entry["before"]["owner_type"] != entry["after"]["owner_type"]
        ):
            raise BridgeError("invalid_history")
        return entry
    except (
        OSError,
        KeyError,
        TypeError,
        ValueError,
        OverflowError,
        RecursionError,
    ) as exc:
        raise BridgeError("invalid_history") from exc


def register(tool, client):
    # A short-lived single-use ticket is also checked against live node references
    # by the Bridge. A new preview supersedes the previous one.
    pending = {}

    @tool
    def flexsim_list_scripts(
        name: Name,
        scope: Literal["object", "flow"] = "object",
        offset: Offset = 0,
        limit: Page = 50,
    ) -> dict:
        """List supported script fields of a top-level 3D object or one Process Flow. Returns metadata without source. Use current flow IDs and names."""
        page = client.request(
            "list_scripts", name=name, scope=scope, offset=offset, limit=limit
        )
        items = page.pop("items")
        total = page["total"]
        verify(
            isinstance(items, list) and len(items) == min(limit, max(0, total - offset))
        )
        end = offset + len(items)
        return page | {
            "scripts": items,
            "offset": offset,
            "limit": limit,
            "next_offset": end if end < total else None,
        }

    @tool
    def flexsim_get_script(
        name: Name,
        property_name: Name,
        node_id: NodeID | None = None,
        expected_name: Name | None = None,
    ) -> dict:
        """Read exact source, numeric default or an unset event without evaluating it. For a flow specify the flow name, node_id and expected activity name."""
        if not client.info:
            client.request("status")
        if client.version < 8:
            if node_id is not None or expected_name is not None:
                raise BridgeError("needs_new_bridge")
            value = client.object(name)["properties"].get(property_name)
            if not isinstance(value, str):
                raise BridgeError("not_a_script_property")
            return {"name": name, "property": property_name, "source": value}
        target = _target(name, property_name, node_id, expected_name)
        row = client.request("read_script", **target)
        state = _state(row, target, editing=False)
        return row | {
            "property": property_name,
            "source": state["value"] if state["kind"] == "script" else None,
        }

    def stage(target, before, desired, *, restoring=False):
        pending.clear()
        ticket = uuid4().hex
        value = desired["value"]
        if desired["kind"] == "script":
            if not isinstance(value, str) or "\x00" in value or len(value) > 24000:
                raise ValueError("Invalid FlexScript text.")
            if (
                not restoring
                and not value.strip()
                and target["key"] != "Code"
                and not target["key"].startswith("On")
            ):
                raise ValueError("Expressions require a nonempty return value.")
        if before == desired:
            raise BridgeError("unchanged_script")
        params = target | {
            "ticket": ticket,
            "value": value,
            "desired_kind": desired["kind"],
            "desired_toggle": desired["toggled"],
        }
        if len(json.dumps(params, ensure_ascii=True, allow_nan=False)) > 29500:
            raise BridgeError("request_too_large")
        # Refuse edits if the original cannot travel back through the same channel.
        if before["kind"] == "script":
            old = before["value"]
            restore = params | {
                "value": old,
                "desired_kind": "script",
                "desired_toggle": 1,
            }
            if (
                len(old) > 24000
                or "\x00" in old
                or len(json.dumps(restore, ensure_ascii=True)) > 29500
            ):
                raise BridgeError("original_too_large")
        result = client.request("preview_script", **params)
        if _state(result, target) != before:
            raise BridgeError("script_changed")
        valid = result.get("valid") == 1
        if valid:
            pending.update(
                id=ticket,
                expires=time.monotonic() + TTL,
                entry={"target": target, "before": before, "after": desired},
            )
        return valid

    @tool
    def flexsim_preview_script(
        name: Name,
        property_name: Name,
        source: Source,
        node_id: NodeID | None = None,
        expected_name: Name | None = None,
    ) -> dict:
        """Preflight one trusted FlexScript replacement and review its exact diff. No model write. Use full source, including parameter declarations. Only the newest valid preview can be committed, for 10 minutes. A syntax check cannot guarantee runtime behavior."""
        _require(client)
        target = _target(name, property_name, node_id, expected_name)
        before = _state(client.request("read_script", **target), target)
        desired = before | {"kind": "script", "value": source, "toggled": 1}
        valid = stage(target, before, desired)
        prior = "" if before["value"] is None else str(before["value"])
        diff = list(
            difflib.unified_diff(
                prior.split("\n"),
                source.split("\n"),
                fromfile=before["kind"],
                tofile="FlexScript",
                lineterm="",
            )
        )
        return {
            "model_id": before["model_id"],
            "target": target,
            "original_kind": before["kind"],
            "valid": valid,
            "preview_id": pending.get("id"),
            "expires_in": TTL if valid else 0,
            "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "diff": "\n".join(diff),
            "diagnostic": None
            if valid
            else "FlexScript syntax preflight failed. Check the FlexSim compiler console.",
            "executed": False,
        }

    def apply(ticket):
        if (
            not pending
            or pending["id"] != ticket
            or time.monotonic() >= pending["expires"]
        ):
            raise BridgeError("invalid_preview")
        entry = pending["entry"]
        pending.clear()
        target = entry["target"]
        if _state(client.request("read_script", **target), target) != entry["before"]:
            raise BridgeError("script_changed")
        history = client.before("write_script", entry)
        history_id = Path(history).stem
        try:
            reply = client.request("write_script", **target, ticket=ticket, confirmed=1)
            verify(reply["model_id"] == entry["before"]["model_id"])
            actual = _state(client.request("read_script", **target), target)
            verify(actual == entry["after"])
        except BridgeError as exc:
            exc.details.update(
                history=history, history_id=history_id, inspect_before_retry=True
            )
            raise
        return {
            "model_id": actual["model_id"],
            "target": target,
            "kind": actual["kind"],
            "verified": True,
            "history": history,
            "history_id": history_id,
        }

    @tool
    def flexsim_set_script(preview_id: Handle, confirm: StrictBool) -> dict:
        """Commit one reviewed preview at stopped time zero. Only with explicit approval of trusted code. It can run later on model events. Does not reset, simulate or save. Never replay on timeout."""
        _require(client)
        if confirm is not True:
            raise BridgeError("confirmation_required")
        return apply(preview_id)

    @tool
    def flexsim_restore_script(history_id: Handle, confirm: StrictBool) -> dict:
        """Undo one confirmed script edit by history_id in the same model generation, only if the written value is still current. Restores code, numeric defaults or an absent trigger. No automatic retries."""
        _require(client)
        if confirm is not True:
            raise BridgeError("confirmation_required")
        entry = _checked_history(client, history_id)
        target = entry["target"]
        current = _state(client.request("read_script", **target), target)
        if current != entry["after"]:
            raise BridgeError("script_changed")
        if not stage(target, current, entry["before"], restoring=True):
            raise BridgeError("restore_preflight_failed")
        return apply(pending["id"])
