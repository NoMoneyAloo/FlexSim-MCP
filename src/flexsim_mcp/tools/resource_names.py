"""Create one global General List or rename an existing List or Group in place."""

from ..client import verify
from ..protocol import BridgeError
from ..validation import Name, check_name


def _catalog(client, query, model_id=None):
    rows = []
    total = None
    while True:
        page = client.request(query, offset=len(rows), limit=100)
        if page["running"]:
            raise BridgeError("simulation_running")
        if page["time"] != 0:
            raise BridgeError("reset_required")
        if model_id is None:
            model_id = page["model_id"]
        if page["model_id"] != model_id:
            raise BridgeError("model_changed")
        if total is None:
            total = page["total"]
        verify(
            page["total"] == total and len(page["items"]) == min(100, total - len(rows))
        )
        rows.extend(page["items"])
        if len(rows) == total:
            return model_id, rows


def register(tool, client):
    def edit(op, name, new_name=None):
        check_name(name)
        creating = op == "create_global_list"
        destination = name if creating else check_name(new_name)
        if not client.explicit:
            raise BridgeError("connect_required")
        if client.version < 5:
            raise BridgeError("needs_new_bridge")
        group = op == "rename_group"
        query = "inspect_groups" if group else "inspect_lists"
        model_id, rows = _catalog(client, query)
        if any(row["name"] == destination for row in rows):
            raise BridgeError("duplicate_name")
        prior = None
        args = {}
        if not creating:
            found = [row for row in rows if row["name"] == name]
            if len(found) != 1:
                raise BridgeError("ambiguous_name" if found else "not_found")
            prior = found[0]
            args["other"] = destination
            if group:
                args["prior_count"] = prior["count"]
            else:
                if (
                    prior.get("scope") != "global"
                    or not {"type", "field_count"} <= prior.keys()
                ):
                    raise BridgeError("unsupported_list")
                args.update(
                    prior_count=prior["content"],
                    prior_type=prior["type"],
                    prior_fields=prior["field_count"],
                    prior_backorders=prior["backorders"],
                )

        history = client.before(op, {"previous": prior, "requested_name": destination})
        try:
            reply = client.request(op, name=name, **args)
            verify(reply["model_id"] == model_id)
            _, after = _catalog(client, query, model_id)
            matches = [row for row in after if row["name"] == destination]
            verify(len(after) == len(rows) + int(creating) and len(matches) == 1)
            actual = matches[0]
            if creating:
                verify(
                    actual.get("type") == "General"
                    and actual.get("scope") == "global"
                    and actual.get("field_count") == 0
                    and actual.get("content") == actual.get("backorders") == 0
                )
            else:
                verify(all(row["name"] != name for row in after))
                verify(actual == prior | {"name": destination}, actual=actual)
        except BridgeError as exc:
            exc.details.update(history=history, inspect_before_retry=True)
            raise
        return {
            "model_id": model_id,
            "name": destination,
            "previous_name": None if creating else name,
            "summary": actual,
            "history": history,
            "verified": True,
        }

    @tool
    def flexsim_create_global_list(name: Name) -> dict:
        """Create an empty global General List with no fields. Requires stopped time zero."""
        return edit("create_global_list", name)

    @tool
    def flexsim_rename_global_list(name: Name, new_name: Name) -> dict:
        """Rename one global List at stopped time zero. Check string references first, they are not rewritten."""
        return edit("rename_global_list", name, new_name)

    @tool
    def flexsim_rename_group(name: Name, new_name: Name) -> dict:
        """Rename one Group at stopped time zero. Check string references first, they are not rewritten."""
        return edit("rename_group", name, new_name)
