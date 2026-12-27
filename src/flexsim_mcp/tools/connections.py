import itertools
from typing import Annotated

from pydantic import Field

from ..client import verify
from ..protocol import BridgeError
from ..validation import Name, Offset, Page
from .model import edges


def register(tool, client):
    def change(source, target, connect):
        before = [client.object(source), client.object(target)]
        history = client.before("connect" if connect else "disconnect", before)
        client.request("connect" if connect else "disconnect", name=source, other=target)
        a, b = client.object(source), client.object(target)
        links = [e for e in edges([a]) if e["target"] == target]
        back = [p for p in b["inputs"] if p[1] == source]
        verify(len(links) == len(back) == int(connect), history=history)
        if connect:
            verify(
                back[0] == [links[0]["input_port"], source, links[0]["output_port"]], history=history
            )
        return {"connections": links, "verified": True, "history": history}

    @tool
    def flexsim_connect_objects(source: Name, target: Name) -> dict:
        """Create one directed flow connection and verify both port ranks."""
        return change(source, target, True)

    @tool
    def flexsim_disconnect_objects(source: Name, target: Name) -> dict:
        """Remove a unique flow connection and check both endpoints."""
        return change(source, target, False)

    @tool
    def flexsim_connect_sequence(
        names: Annotated[list[Name], Field(min_length=2, max_length=32)],
    ) -> dict:
        """Connect distinct objects in order. Refuse duplicate links. Batch is not atomic."""
        if len(set(names)) != len(names):
            raise ValueError("Repeated name in sequence")
        rows = [client.object(n) for n in names]
        for a, b in itertools.pairwise(rows):
            if a["type"] not in ("Source", "Processor", "Queue") or b["type"] not in (
                "Processor",
                "Queue",
                "Sink",
            ):
                raise ValueError("Unsupported flow endpoints")
            if any(e["target"] == b["name"] for e in edges([a])):
                raise BridgeError("duplicate_connection")
        done = []
        for a, b in itertools.pairwise(names):
            try:
                done.extend(change(a, b, True)["connections"])
            except BridgeError as exc:
                exc.details.update(verified=done, check=[a, b])
                raise
        return {"connections": done}

    @tool
    def flexsim_list_ports(name: Name) -> dict:
        """List inputs and outputs as [local rank, peer name, peer rank]."""
        obj = client.object(name)
        return {k: obj[k] for k in ("name", "inputs", "outputs")}

    @tool
    def flexsim_get_connections(offset: Offset = 0, limit: Page = 100) -> dict:
        """List directed flow links, paginated by source object. Port ranks start at one."""
        page = client.request("list", offset=offset, limit=limit)
        sources = page.pop("objects")
        end = offset + len(sources)
        return page | {
            "connections": edges(sources),
            "offset": offset,
            "next_offset": end if end < page["total"] else None,
        }
