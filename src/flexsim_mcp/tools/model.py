from collections import Counter

from ..validation import Name, Offset, Page


def edges(rows):
    return [
        {"source": r["name"], "output_port": port, "target": peer, "input_port": back, "type": "flow"}
        for r in rows
        for port, peer, back in r["outputs"]
    ]


def register(tool, client):
    @tool
    def flexsim_get_model_info() -> dict:
        """Read model identity, file path, time unit, warm-up, run status and object count."""
        page = client.request("list", limit=1)
        page.pop("objects")
        return page

    @tool
    def flexsim_list_objects(offset: Offset = 0, limit: Page = 50) -> dict:
        """Page through top-level 3D objects, coordinates, ranked ports, properties and labels."""
        page = client.request("list", offset=offset, limit=limit)
        end = offset + len(page["objects"])
        return page | {"offset": offset, "next_offset": end if end < page["total"] else None}

    @tool
    def flexsim_find_object(name: Name) -> dict:
        """Find one top-level object by exact literal name. Duplicate names are ambiguous."""
        return client.object(name)

    @tool
    def flexsim_get_object_info(name: Name) -> dict:
        """Read a named object's class, path, position, properties, labels and port arrays."""
        return client.object(name)

    @tool
    def flexsim_get_model_tree(offset: Offset = 0, limit: Page = 50) -> dict:
        """Read one page of first-level 3D object paths only."""
        page = client.request("list", offset=offset, limit=limit)
        page["objects"] = [{key: r[key] for key in ("name", "type", "path")} for r in page["objects"]]
        return page

    @tool
    def flexsim_get_model_summary(offset: Offset = 0, limit: Page = 100) -> dict:
        """Summarize one page by class and count outgoing flow connections."""
        page = client.request("list", offset=offset, limit=limit)
        rows = page.pop("objects")
        return page | {
            "classes_in_page": dict(Counter(r["type"] for r in rows)),
            "connections_in_page": len(edges(rows)),
            "offset": offset,
        }

    @tool
    def flexsim_validate_model(offset: Offset = 0, limit: Page = 100) -> dict:
        """Check page-local duplicate names, missing flow ports and reciprocal ranks. Does not compile scripts."""
        page = client.request("list", offset=offset, limit=limit)
        rows = page.pop("objects")
        issues = []
        names = Counter(r["name"] for r in rows)
        peers = {r["name"]: r for r in rows}
        for row in rows:
            n = row["name"]
            if names[n] > 1:
                issues.append([n, "duplicate_name"])
            if row["type"] in ("Processor", "Queue", "Sink") and not row["inputs"]:
                issues.append([n, "missing_input"])
            if row["type"] in ("Processor", "Queue", "Source") and not row["outputs"]:
                issues.append([n, "missing_output"])
            for port, peer, back in row["outputs"]:
                if peer in peers and [back, n, port] not in peers[peer]["inputs"]:
                    issues.append([n, "port_mismatch", peer])
        return page | {"issues": issues, "checked": len(rows), "scope": "page only"}
