"""Guarded Process Flow construction and topology edits at stopped time zero."""

from contextlib import contextmanager
from math import isclose
from typing import Annotated

from pydantic import Field, StrictBool

from ..client import verify
from ..protocol import BridgeError
from ..validation import Coord, Name, check_name
from .flow_edit import Delay, NodeID
from .flow_graph import CONNECT, DISCONNECT, RECONNECT, Activity, plan_delete, plan_edge
from .flow_labels import LabelName, LabelValue, managed_assignment
from .resource_names import _catalog

DecisionPort = Annotated[int, Field(strict=True, ge=1, le=2)]
DecisionTime = Annotated[int, Field(strict=True, ge=1, le=1_000_000_000)]
Interval = Annotated[float, Field(strict=True, gt=0, le=1e12, allow_inf_nan=False)]


def _require(client, version):
    if not client.explicit:
        raise BridgeError("connect_required")
    if client.version < version:
        raise BridgeError("needs_new_bridge")


def _snapshot(client, name):
    _require(client, 6)
    nodes = []
    while True:
        start = len(nodes)
        page = client.request("inspect_flows", name=name, offset=start, limit=100)
        if page["running"]:
            raise BridgeError("simulation_running")
        if page["time"] != 0:
            raise BridgeError("reset_required")
        if not start:
            model_id, count = page["model_id"], page["total"]
        if (
            page["model_id"] != model_id
            or page["name"] != name
            or page["total"] != count
        ):
            raise BridgeError("flow_changed")
        batch = page["items"]
        verify(len(batch) == min(100, count - start))
        for node in batch:
            verify(node["id"] == len(nodes) + 1 and isinstance(node["edges"], list))
            nodes.append(node)
        if len(nodes) == count:
            return model_id, nodes


@contextmanager
def _recorded(client, op, previous):
    history = client.before(op, previous)
    try:
        yield history
    except BridgeError as exc:
        exc.details.update(history=history, inspect_before_retry=True)
        raise


def _edit_catalog(client, name, *, create):
    _require(client, 7)
    check_name(name)
    model_id, rows = _catalog(client, "inspect_flows")
    matches = [r for r in rows if r["name"] == name]
    args = {"name": name, "flow_count": len(rows)}
    previous = {"name": name, "flows": rows}
    if create:
        if matches:
            raise BridgeError("duplicate_name")
        op = "create_process_flow"
    else:
        if len(matches) != 1:
            raise BridgeError("ambiguous_name" if matches else "not_found")
        op = "delete_process_flow"
        current_id, nodes = _snapshot(client, name)
        if current_id != model_id or matches[0]["node_count"] != len(nodes):
            raise BridgeError("flow_changed")
        if any(n["type"] != "DisplayBlock" or n["edges"] for n in nodes):
            raise BridgeError("flow_not_empty")
        previous["nodes"] = nodes
        args.update(node_count=len(nodes), confirmed=1)

    with _recorded(client, op, previous) as history:
        reply = client.request(op, **args)
        verify(reply["model_id"] == model_id)
        _, after = _catalog(client, "inspect_flows", model_id)
        if create:
            added = [r for r in after if r["name"] == name]
            verify(len(added) == 1 and [r for r in after if r["name"] != name] == rows)
            current_id, nodes = _snapshot(client, name)
            verify(
                current_id == model_id
                and added[0]["node_count"] == len(nodes)
                and all(n["type"] == "DisplayBlock" and not n["edges"] for n in nodes)
            )
            result = {"nodes": nodes, "node_count": len(nodes)}
        else:
            verify(after == [r for r in rows if r["name"] != name])
            result = {"removed": name}
    return {
        "model_id": model_id,
        "name": name,
        "flow_count": len(after),
        "history": history,
        "verified": True,
        **result,
    }


def register(tool, client):
    def commit(op, name, model_id, before, args, check):
        previous = {"name": name, "nodes": before, "requested": args}
        with _recorded(client, op, previous) as history:
            reply = client.request(op, name=name, node_count=len(before), **args)
            current_id, after = _snapshot(client, name)
            verify(model_id == reply["model_id"] == current_id)
            result = check(after)
        return {
            "model_id": model_id,
            "name": name,
            "node_count": len(after),
            "history": history,
            "verified": True,
            **result,
        }

    @tool
    def flexsim_create_process_flow(name: Name) -> dict:
        """Create a uniquely named empty General Process Flow at stopped time zero. Returns its initial nodes."""
        return _edit_catalog(client, name, create=True)

    @tool
    def flexsim_delete_process_flow(name: Name, confirm: StrictBool) -> dict:
        """Delete one empty flow only with explicit confirmation. Check references before deletion. No automatic undo."""
        if confirm is not True:
            raise BridgeError("confirmation_required")
        return _edit_catalog(client, name, create=False)

    @tool
    def flexsim_delete_process_flow_activity(
        name: Name, node_id: NodeID, expected_name: Name, confirm: StrictBool
    ) -> dict:
        """Delete one disconnected InterArrivalSource, Delay, Decide, Sink, empty CustomCode (Bridge 8) or managed AssignLabels (Bridge 9) with explicit confirmation. Check references first. Refresh IDs afterwards."""
        if confirm is not True:
            raise BridgeError("confirmation_required")
        _require(client, 7)
        model_id, before = _snapshot(client, name)
        args, check = plan_delete(
            before, node_id, expected_name, bridge_version=client.version
        )
        return commit(
            "delete_process_flow_activity", name, model_id, before, args, check
        )

    @tool
    def flexsim_create_process_flow_activity(
        name: Name,
        activity_type: Activity,
        activity_name: Name,
        x: Coord,
        y: Coord,
        delay: Delay | None = None,
        inter_arrival_time: Interval | None = None,
        arrival_at_time_zero: StrictBool = True,
        decision_port: DecisionPort | None = None,
        decision_time: DecisionTime | None = None,
        label_name: LabelName | None = None,
        label_value: LabelValue | None = None,
        decision_label: LabelName | None = None,
        decision_value: LabelValue | None = None,
    ) -> dict:
        """Create an unconnected activity at stopped time zero. Use canvas x,y. Specify delay for Delay or inter_arrival_time for InterArrivalSource. Bridge 8 creates CustomCode empty. Write its script separately.

        Bridge 9 AssignLabels requires label_name (ASCII identifier up to 64 characters, no Token members) and one constant numeric label_value for the current Token.
        Decide selects decision_port 1 (default) or 2. Optional decision_time switches to the other port at that model time. Alternatively, on Bridge 9, supply decision_label and decision_value together. Only an equal numeric Token label takes decision_port. Missing, nonnumeric or unequal values take the other port. Wire both outputs before running.
        """
        check_name(activity_name)
        if activity_type == "AssignLabels":
            _require(client, 9)
            if label_name is None or label_value is None:
                raise ValueError("AssignLabels requires label_name and label_value.")
        elif label_name is not None or label_value is not None:
            raise ValueError("Only AssignLabels takes label_name or label_value.")
        if activity_type == "CustomCode":
            _require(client, 8)
        if activity_type == "Decide":
            _require(client, 7)
            if decision_label is not None or decision_value is not None:
                _require(client, 9)
                if decision_label is None or decision_value is None:
                    raise ValueError(
                        "Specify decision_label and decision_value together."
                    )
                if decision_time is not None:
                    raise ValueError("Choose a label condition or decision_time.")
            if decision_port is None:
                decision_port = 1
        elif any(
            value is not None
            for value in (decision_port, decision_time, decision_label, decision_value)
        ):
            raise ValueError("Only a Decide takes decision parameters.")
        if (activity_type == "Delay") != (delay is not None):
            raise ValueError("Provide delay only and always for a Delay.")
        if (activity_type == "InterArrivalSource") != (inter_arrival_time is not None):
            raise ValueError(
                "Provide inter_arrival_time only and always for an InterArrivalSource."
            )
        if activity_type != "InterArrivalSource" and not arrival_at_time_zero:
            raise ValueError("Only an InterArrivalSource takes arrival_at_time_zero.")
        model_id, before = _snapshot(client, name)
        if any(node["name"] == activity_name for node in before):
            raise BridgeError("duplicate_name")
        args = {
            "other": activity_name,
            "key": activity_type,
            "x": x,
            "y": y,
            "delay": delay if delay is not None else 0,
            "inter_arrival_time": inter_arrival_time
            if inter_arrival_time is not None
            else 0,
            "arrival_at_time_zero": int(arrival_at_time_zero),
        }
        if activity_type == "Decide":
            args["decision_port"] = decision_port
            if decision_time is not None:
                args["decision_time"] = decision_time
            elif decision_label is not None:
                args.update(
                    decision_label=decision_label, decision_value=decision_value
                )
        elif activity_type == "AssignLabels":
            args.update(label_name=label_name, label_value=label_value)

        def check(after):
            verify(len(after) == len(before) + 1 and after[:-1] == before)
            node = after[-1]
            verify(
                node["type"] == activity_type
                and node["name"] == activity_name
                and node["edges"] == []
                and all(
                    isinstance(node.get(axis), (int, float))
                    and isclose(node[axis], args[axis], abs_tol=1e-5)
                    for axis in ("x", "y")
                ),
                actual=node,
            )
            if activity_type == "Delay":
                verify(
                    node.get("delay_kind") == "constant" and node.get("delay") == delay
                )
            elif activity_type == "InterArrivalSource":
                verify(
                    node.get("inter_arrival_time") == inter_arrival_time
                    and node.get("arrival_at_time_zero") == int(arrival_at_time_zero)
                )
            elif activity_type == "Decide":
                verify(
                    type(node.get("decision_port")) in (int, float)
                    and node["decision_port"] == decision_port
                    and node.get("decision_time") == decision_time
                    and node.get("decision_label") == decision_label
                    and node.get("decision_value") == decision_value
                    and (
                        decision_label is None
                        or type(node["decision_value"]) in (int, float)
                    ),
                    actual=node,
                )
            elif activity_type == "CustomCode":
                verify(node.get("code_empty") == 1)
            elif activity_type == "AssignLabels":
                verify(
                    managed_assignment(node)
                    and node["label_name"] == label_name
                    and node["label_value"] == label_value,
                    actual=node,
                )
            return {"node": node}

        return commit(
            "create_process_flow_activity", name, model_id, before, args, check
        )

    def edit_edge(
        op,
        name,
        source_id,
        target_id,
        expected_source,
        expected_target,
        new_target_id=None,
        expected_new_target=None,
    ):
        if op != CONNECT:
            _require(client, 7)
        if source_id in (target_id, new_target_id):
            raise BridgeError("flow_cycle")
        model_id, before = _snapshot(client, name)
        args, check = plan_edge(
            op,
            before,
            client.version,
            source_id,
            target_id,
            expected_source,
            expected_target,
            new_target_id,
            expected_new_target,
        )
        return commit(op, name, model_id, before, args, check)

    @tool
    def flexsim_connect_process_flow_activities(
        name: Name,
        source_id: NodeID,
        target_id: NodeID,
        expected_source: Name,
        expected_target: Name,
    ) -> dict:
        """Link InterArrivalSource, Delay or Decide to Delay, Decide or Sink. Bridge 7 supports two ordered Decide outputs and merges by port. Bridge 8 accepts CustomCode and Bridge 9 accepts managed AssignLabels on either end with one output. Stack at equal x and target y = source y + height. Rejects cycles."""
        return edit_edge(
            CONNECT, name, source_id, target_id, expected_source, expected_target
        )

    @tool
    def flexsim_disconnect_process_flow_activities(
        name: Name,
        source_id: NodeID,
        target_id: NodeID,
        expected_source: Name,
        expected_target: Name,
    ) -> dict:
        """Remove one exact link without deleting activities. Removing the first Decide output promotes the second to port 1. Finish rewiring before running."""
        return edit_edge(
            DISCONNECT, name, source_id, target_id, expected_source, expected_target
        )

    @tool
    def flexsim_reconnect_process_flow_activities(
        name: Name,
        source_id: NodeID,
        target_id: NodeID,
        expected_source: Name,
        expected_target: Name,
        new_target_id: NodeID,
        expected_new_target: Name,
    ) -> dict:
        """Redirect the exact existing source to target link to new_target_id in the same flow. Preserves output rank. Rejects duplicate links and cycles."""
        return edit_edge(
            RECONNECT,
            name,
            source_id,
            target_id,
            expected_source,
            expected_target,
            new_target_id,
            expected_new_target,
        )
