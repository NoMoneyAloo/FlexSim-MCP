"""Read-only model resources. Names are compared literally, never used as tree paths."""

from typing import Annotated

from pydantic import Field

from ..client import verify
from ..validation import Name, Page

Offset = Annotated[int, Field(ge=0, le=2_147_483_646)]

Partition = Annotated[float, Field(allow_inf_nan=False, strict=True)] | Name


def register(tool, client):
    def fetch(op, field, offset, limit, **where):
        page = client.request(op, offset=offset, limit=limit, **where)
        items = page.pop("items", None)
        total = page.get("total")
        verify(
            isinstance(total, int)
            and total >= 0
            and isinstance(items, list)
            and len(items) == min(limit, max(0, total - offset))
        )
        end = offset + len(items)
        return page | {
            field: items,
            "offset": offset,
            "limit": limit,
            "next_offset": end if end < total else None,
        }

    @tool
    def flexsim_list_model_parameters(
        table: Name | None = None, offset: Offset = 0, limit: Page = 50
    ) -> dict:
        """List parameter tables and stored scalar values, optionally filtered by exact table name. No script evaluation."""
        return fetch(
            "inspect_parameters", "parameters", offset, limit, name=table or ""
        )

    @tool
    def flexsim_get_model_parameter(name: Name, table: Name | None = None) -> dict:
        """Read one parameter by literal name. Specify table to disambiguate. Dynamic or unsupported values are omitted."""
        page = fetch(
            "inspect_parameters", "parameters", 0, 1, name=table or "", key=name
        )
        verify(page["total"] == 1)
        page["parameter"] = page.pop("parameters")[0]
        return page

    @tool
    def flexsim_list_groups(offset: Offset = 0, limit: Page = 50) -> dict:
        """List model Groups with direct member counts (not recursive)."""
        return fetch("inspect_groups", "groups", offset, limit)

    @tool
    def flexsim_get_group(name: Name, offset: Offset = 0, limit: Page = 50) -> dict:
        """Page through the direct members of a named Group, with rank, name, class and path."""
        return fetch("inspect_groups", "members", offset, limit, name=name)

    @tool
    def flexsim_list_lists(offset: Offset = 0, limit: Page = 50) -> dict:
        """List global Lists, field names and all-partition content and backorder counts. Excludes Process Flow local Lists."""
        return fetch("inspect_lists", "lists", offset, limit)

    @tool
    def flexsim_get_list(
        name: Name,
        partition: Partition | None = None,
        partition_object: Name | None = None,
        offset: Offset = 0,
        limit: Page = 50,
    ) -> dict:
        """Read one global List partition without pulling. Supply a scalar partition (default 0) OR a unique top-level partition_object name."""
        if partition is not None and partition_object is not None:
            raise ValueError("Choose partition or partition_object, not both.")
        return fetch(
            "inspect_lists",
            "entries",
            offset,
            limit,
            name=name,
            partition=0 if partition is None else partition,
            other=partition_object or "",
        )

    @tool
    def flexsim_list_process_flows(offset: Offset = 0, limit: Page = 50) -> dict:
        """List Process Flow names and direct node counts, including resources and display blocks."""
        return fetch("inspect_flows", "flows", offset, limit)

    @tool
    def flexsim_get_process_flow(
        name: Name, offset: Offset = 0, limit: Page = 50
    ) -> dict:
        """Read direct flow nodes, List bindings and edges. Bridge 6 adds canvas coordinates and available aggregate tokens_in and Delay token_count. Bridge 7 reads fixed Decide ports and managed time switches. Bridge 9 reports managed AssignLabels (label_managed, label_name, label_value) and Decide equality rules (decision_label, decision_value, decision_port) without evaluating expressions. IDs are local ranks. Refresh before editing."""
        return fetch("inspect_flows", "nodes", offset, limit, name=name)
