"""Validate one Process Flow topology edit and predict its exact readback."""

from typing import Literal, get_args

from ..client import verify
from ..protocol import BridgeError
from .flow_labels import guard_assignment

Activity = Literal[
    "InterArrivalSource", "Delay", "Sink", "Decide", "CustomCode", "AssignLabels"
]
CONNECT = "connect_process_flow_activities"
DISCONNECT = "disconnect_process_flow_activities"
RECONNECT = "reconnect_process_flow_activities"


def _node(nodes, node_id, name, bridge_version):
    if not 1 <= node_id <= len(nodes):
        raise BridgeError("not_found")
    node = nodes[node_id - 1]
    if node["name"] != name:
        raise BridgeError("flow_changed")
    if node["type"] == "CustomCode" and bridge_version < 8:
        raise BridgeError("needs_new_bridge")
    guard_assignment(node, bridge_version)
    return node


def _incoming(nodes, target_id):
    return [
        edge for node in nodes for edge in node["edges"] if edge["target"] == target_id
    ]


def _check_destination(nodes, source, target, branching):
    # Only explicit ports can merge. A stacked activity has one previous link.
    incoming = _incoming(nodes, target["id"])
    if incoming and (not branching or any(e["kind"] != "port" for e in incoming)):
        raise BridgeError("already_connected")
    if any(e["target"] == target["id"] for e in source["edges"]):
        raise BridgeError("already_connected")

    # Reachability includes every arm of downstream decisions.
    pending = [target["id"]]
    seen = set()
    while pending:
        node_id = pending.pop()
        if node_id == source["id"]:
            raise BridgeError("flow_cycle")
        if node_id is None or not 1 <= node_id <= len(nodes):
            raise BridgeError("unresolved_edge")
        if node_id not in seen:
            seen.add(node_id)
            pending.extend(edge["target"] for edge in nodes[node_id - 1]["edges"])
    return incoming


def plan_delete(nodes, node_id, expected_name, *, bridge_version):
    removed = _node(nodes, node_id, expected_name, bridge_version)
    if removed["type"] not in get_args(Activity):
        raise BridgeError("unsupported_activity")
    # IDs are ranks. A repeated deletion must not match a same-named successor.
    if any(n["id"] != node_id and n["name"] == expected_name for n in nodes):
        raise BridgeError("ambiguous_name")
    if removed["edges"] or _incoming(nodes, node_id):
        raise BridgeError("connected_activity")
    if removed["type"] == "CustomCode" and removed.get("code_empty") != 1:
        raise BridgeError("script_not_empty")

    # Direct child ranks are both node IDs and edge targets.
    def renumber(rank):
        if rank is None or not 1 <= rank <= len(nodes):
            raise BridgeError("unresolved_edge")
        return rank - 1 if rank > node_id else rank

    expected = []
    for node in nodes:
        if node["id"] == node_id:
            continue
        edges = [edge | {"target": renumber(edge["target"])} for edge in node["edges"]]
        expected.append(node | {"id": renumber(node["id"]), "edges": edges})

    def check(after):
        verify(after == expected)
        return {"removed": removed}

    args = {
        "key": expected_name,
        "node_id": node_id,
        "node_type": removed["type"],
        "confirmed": 1,
    }
    if removed["type"] == "AssignLabels":
        args.update(
            label_name=removed["label_name"], label_value=removed["label_value"]
        )
    return args, check


def plan_edge(
    op,
    nodes,
    bridge_version,
    source_id,
    target_id,
    expected_source,
    expected_target,
    new_target_id=None,
    expected_new_target=None,
):
    branching = bridge_version >= 7
    source = _node(nodes, source_id, expected_source, bridge_version)
    target = _node(nodes, target_id, expected_target, bridge_version)
    destination = (
        _node(nodes, new_target_id, expected_new_target, bridge_version)
        if op == RECONNECT
        else target
    )
    allowed = set(get_args(Activity))
    if not branching:
        allowed.remove("Decide")
    if (
        source["type"] not in allowed - {"Sink"}
        or target["type"] not in allowed - {"InterArrivalSource"}
        or destination["type"] not in allowed - {"InterArrivalSource"}
    ):
        raise BridgeError("unsupported_activity")
    edges = source["edges"]
    decision = source["type"] == "Decide"
    capacity = 2 if decision else 1
    if op == CONNECT and len(edges) >= capacity:
        raise BridgeError("already_connected")
    if len(edges) > capacity:
        raise BridgeError("unsupported_outputs")
    for rank, edge in enumerate(edges, 1):
        if edge["target"] is None or not 1 <= edge["target"] <= len(nodes):
            raise BridgeError("unresolved_edge")
        if edge["kind"] == "port":
            if edge.get("port") != rank:
                raise BridgeError("unsupported_outputs")
        elif (
            edge["kind"] != "next"
            or decision
            or (branching and nodes[edge["target"] - 1]["type"] == "Decide")
        ):
            raise BridgeError("unsupported_outputs")
    if op == CONNECT:
        index = len(edges)
    else:
        matches = [i for i, e in enumerate(edges) if e["target"] == target_id]
        if not matches:
            raise BridgeError("not_connected")
        if len(matches) > 1:
            raise BridgeError("ambiguous_edge")
        index = matches[0]
    if op != DISCONNECT:
        incoming = _check_destination(nodes, source, destination, branching)

    args = {
        "source_id": source_id,
        "target_id": target_id,
        "key": expected_source,
        "other": expected_target,
        "source_type": source["type"],
        "target_type": target["type"],
    }
    if branching:
        args.update(
            edge_kind="auto" if op == CONNECT else edges[index]["kind"],
            port=index + 1,
            source_outputs=len(edges),
            target_inputs=len(_incoming(nodes, target_id)),
        )
    if op == RECONNECT:
        args.update(
            new_target_id=new_target_id,
            new_target_name=expected_new_target,
            new_target_type=destination["type"],
            new_target_inputs=len(incoming),
        )

    def check(after):
        verify(len(after) == len(nodes))
        updated = after[source_id - 1]
        wanted = edges.copy()
        if op == DISCONNECT:
            edge = wanted.pop(index)
            # Removing the first arm promotes port 2 to port 1.
            if wanted:
                wanted[0] = wanted[0] | {"port": 1}
        else:
            verify(len(updated["edges"]) > index, actual=updated)
            edge = updated["edges"][index]
            dest = destination["id"]
            port = {"kind": "port", "port": index + 1, "target": dest}
            stacked = {"kind": "next", "target": dest}
            can_stack = (
                not decision and destination["type"] != "Decide" and not incoming
            )
            verify(
                edge == port or (can_stack and edge == stacked),
                actual=updated,
            )
            wanted[index : index + 1] = [edge]
        expected = nodes.copy()
        expected[source_id - 1] = source | {"edges": wanted}
        verify(after == expected)
        result = {"source": updated, "target": destination, "edge": edge}
        if op == RECONNECT:
            result["previous_target"] = target
        return result

    return args, check
