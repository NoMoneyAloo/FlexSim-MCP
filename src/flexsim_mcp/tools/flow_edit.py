"""Guarded edits of existing Process Flow nodes. Never evaluate model text."""

from typing import Annotated

from pydantic import Field

from ..client import verify
from ..protocol import BridgeError
from ..validation import Name, check_name
from .flow_labels import guard_assignment

NodeID = Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]
Delay = Annotated[float, Field(strict=True, ge=0, le=1e12, allow_inf_nan=False)]


def register(tool, client):
    def read(name, node_id):
        if not client.explicit:
            raise BridgeError("connect_required")
        if client.version < 5:
            raise BridgeError("needs_new_bridge")
        state = client.request("inspect_flows", name=name, offset=node_id - 1, limit=1)
        if state["running"]:
            raise BridgeError("simulation_running")
        if state["time"] != 0:
            raise BridgeError("reset_required")
        verify(state["name"] == name)
        node = None
        if node_id <= state["total"]:
            verify(len(state["items"]) == 1 and state["items"][0]["id"] == node_id)
            node = state["items"][0]
        return state, node

    def edit(op, name, node_id=1, expected_name=None, **args):
        state, node = read(name, node_id)
        renamed = op == "rename_process_flow"
        destination = args["other"] if renamed else name
        expected = node
        if "other" in args:
            check_name(args["other"])
        if not renamed:
            if node is None:
                raise BridgeError("not_found")
            if node["name"] != expected_name:
                raise BridgeError("flow_changed")
            args.update(node_type=node["type"], key=expected_name, node_id=node_id)
            if op == "rename_process_flow_node":
                if node["type"] in {"DisplayBlock", "Unknown"}:
                    raise BridgeError("unsupported_activity")
                guard_assignment(node, client.version)
                expected = node | {"name": args["other"]}
            elif op == "set_process_flow_delay":
                if node["type"] != "Delay" or node.get("delay_kind") != "constant":
                    raise BridgeError("unsupported_delay")
                if node["delay"] != args["expected_delay"]:
                    raise BridgeError("flow_changed")
                expected = node | {"delay": args["delay"]}
            elif op == "swap_process_flow_outputs":
                edges = node["edges"]
                a, b = args["first_target"], args["second_target"]
                if node["type"] != "Decide" or len(edges) != 2 or a == b:
                    raise BridgeError("unsupported_outputs")
                if edges != [
                    {"kind": "port", "port": 1, "target": a},
                    {"kind": "port", "port": 2, "target": b},
                ]:
                    raise BridgeError("flow_changed")
                expected = node | {
                    "edges": [edges[0] | {"target": b}, edges[1] | {"target": a}]
                }
        history = client.before(op, {"name": name, "node": node, "requested": args})
        try:
            reply = client.request(op, name=name, node_count=state["total"], **args)
            after, actual = read(destination, node_id)
            verify(
                after["model_id"] == state["model_id"] == reply["model_id"]
                and after["total"] == state["total"]
                and actual == expected,
                actual=actual,
            )
        except BridgeError as exc:
            exc.details.update(history=history, inspect_before_retry=True)
            raise
        return {
            "model_id": state["model_id"],
            "name": destination,
            "previous_name": name,
            "node_count": after["total"],
            "node": None if renamed else actual,
            "history": history,
            "verified": True,
        }

    @tool
    def flexsim_rename_process_flow(name: Name, new_name: Name) -> dict:
        """Rename one Process Flow at time zero. Review string references first, they are not rewritten."""
        return edit("rename_process_flow", name, other=new_name)

    @tool
    def flexsim_rename_process_flow_node(
        name: Name, node_id: NodeID, expected_name: Name, new_name: Name
    ) -> dict:
        """Rename a direct activity by flow name, current ID and exact old name. Check text references before editing."""
        return edit(
            "rename_process_flow_node", name, node_id, expected_name, other=new_name
        )

    @tool
    def flexsim_set_process_flow_delay(
        name: Name,
        node_id: NodeID,
        expected_name: Name,
        expected_delay: Delay,
        delay: Delay,
    ) -> dict:
        """Change a constant Delay duration in model time units. Expressions are never overwritten."""
        return edit(
            "set_process_flow_delay",
            name,
            node_id,
            expected_name,
            expected_delay=expected_delay,
            delay=delay,
        )

    @tool
    def flexsim_swap_process_flow_outputs(
        name: Name,
        node_id: NodeID,
        expected_name: Name,
        first_target: NodeID,
        second_target: NodeID,
    ) -> dict:
        """Swap the two output ports of one Decide at time zero. Supply current target IDs in port order. This can change routing."""
        return edit(
            "swap_process_flow_outputs",
            name,
            node_id,
            expected_name,
            first_target=first_target,
            second_target=second_target,
        )
