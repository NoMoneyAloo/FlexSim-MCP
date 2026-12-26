"""Single-entry changes to global Lists. No pull queries or backorder fulfillment."""

from typing import Annotated

from pydantic import Field

from ..client import verify
from ..protocol import BridgeError
from ..validation import Name, check_name
from .inspection import Partition

Count = Annotated[int, Field(strict=True, ge=0, le=2_147_483_646)]
Rank = Annotated[int, Field(strict=True, ge=1, le=2_147_483_646)]


def register(tool, client):
    def edit(name, total, rank, value, object_name, partition, partition_object):
        if (value is None) == (object_name is None):
            raise ValueError("Specify one scalar value or one object name.")
        if partition is not None and partition_object is not None:
            raise ValueError("Choose partition or partition_object, not both.")
        for scalar in (value, partition):
            if isinstance(scalar, str) and any(ord(c) < 32 for c in scalar):
                raise ValueError("Control characters are not supported.")
            if isinstance(scalar, (float, int)) and abs(scalar) >= 2**53:
                raise ValueError("Value or partition outside safe numeric range.")
        if not client.explicit:
            raise BridgeError("connect_required")
        if client.version < 5:
            raise BridgeError("needs_new_bridge")

        inserting = rank is None
        op = "push_list_entry" if inserting else "remove_list_entry"
        if inserting:
            rank = total + 1
        elif rank > total:
            raise BridgeError("invalid_rank")
        target = {
            "name": check_name(name),
            "partition": 0 if partition is None else partition,
            "other": check_name(partition_object) if partition_object else "",
        }
        expected = (
            {"kind": "node", "name": check_name(object_name)}
            if object_name is not None
            else {"kind": "scalar", "value": value}
        )

        def read():
            return client.request("inspect_lists", **target, offset=rank - 1, limit=2)

        before = read()
        if before["running"]:
            raise BridgeError("simulation_running")
        info = before["list"]
        if info.get("type") != "General" or info.get("field_count") != 0:
            raise BridgeError("unsupported_list")
        if before["list"]["backorders"] or before["partition_backorders"]:
            raise BridgeError("list_has_backorders")
        if before["total"] != total:
            raise BridgeError("list_changed")
        verify(len(before["items"]) == min(2, total - rank + 1))
        if not inserting:
            row = before["items"][0]
            if row["rank"] != rank or not expected.items() <= row.items():
                raise BridgeError("list_changed")
        history = client.before(op, before)
        try:
            reply = client.request(
                op,
                **target,
                expected_total=total,
                prior_content=before["list"]["content"],
                prior_time=before["time"],
                rank=rank,
                key=object_name or "",
                value=value if value is not None else 0,
            )
            after = read()
            delta = 1 if inserting else -1
            if object_name is not None:
                expected["path"] = reply["object_path"]
            if inserting:
                verify(after["items"] == [expected | {"rank": rank}])
            else:
                verify(before["items"][0] == expected | {"rank": rank})
                # The successor moves into the deleted rank unless it was the tail.
                successor = [row | {"rank": rank} for row in before["items"][1:]]
                verify(after["items"][:1] == successor)
            verify(
                after["model_id"] == reply["model_id"] == before["model_id"]
                and not after["running"]
                and after["time"] == before["time"]
                and after["total"] == reply["total"] == total + delta
                and after["list"]["content"]
                == reply["content"]
                == before["list"]["content"] + delta
                and not after["partition_backorders"]
                and not after["list"]["backorders"]
            )
        except BridgeError as exc:
            exc.details.update(history=history, inspect_before_retry=True)
            raise
        return {
            "model_id": after["model_id"],
            "name": name,
            "partition_object": partition_object,
            "partition": None if partition_object else target["partition"],
            "entry": expected | {"rank": rank},
            "total": after["total"],
            "content": after["list"]["content"],
            "history": history,
            "verified": True,
        }

    @tool
    def flexsim_push_list_entry(
        name: Name,
        expected_total: Count,
        value: Partition | None = None,
        object_name: Name | None = None,
        partition: Partition | None = None,
        partition_object: Name | None = None,
    ) -> dict:
        """Append a scalar or named object to a global General List. Use get_list's partition total. Stopped, no fields/backorders. Native triggers/statistics may run. Never replay."""
        return edit(
            name, expected_total, None, value, object_name, partition, partition_object
        )

    @tool
    def flexsim_remove_list_entry(
        name: Name,
        expected_total: Count,
        rank: Rank,
        expected_value: Partition | None = None,
        expected_object: Name | None = None,
        partition: Partition | None = None,
        partition_object: Name | None = None,
    ) -> dict:
        """Remove one global General List entry by 1-based rank, partition total and exact scalar or named object. Stopped, no fields/backorders. Native statistics change. Never replay."""
        return edit(
            name,
            expected_total,
            rank,
            expected_value,
            expected_object,
            partition,
            partition_object,
        )
