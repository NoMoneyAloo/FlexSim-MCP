"""Change one direct membership at a time, preserving all other members in order."""

from ..client import verify
from ..protocol import BridgeError
from ..validation import Name, check_name


def _ready(state, model_id):
    if state["model_id"] != model_id:
        raise BridgeError("model_changed")
    if state["running"]:
        raise BridgeError("simulation_running")
    if state["time"] != 0:
        raise BridgeError("reset_required")


def _members(client, name, model_id):
    paths = []
    total = None
    while True:
        page = client.request("inspect_groups", name=name, offset=len(paths), limit=100)
        _ready(page, model_id)
        if total is None:
            total = page["total"]
        verify(
            page["name"] == name
            and page["total"] == total
            and len(page["items"]) == min(100, total - len(paths))
        )
        for row in page["items"]:
            verify(row["rank"] == len(paths) + 1)
            if not row.get("path"):
                raise BridgeError("unresolved_member")
            paths.append(row["path"])
        if len(paths) == total:
            return paths


def register(tool, client):
    def edit(op, name, member=None):
        check_name(name)
        if member is not None:
            check_name(member)
        if not client.explicit:
            raise BridgeError("connect_required")
        if client.version < 5:
            raise BridgeError("needs_new_bridge")
        state = client.request("status")
        model_id = state["model_id"]
        _ready(state, model_id)
        args = {"name": name}
        if op == "create_group":
            try:
                _members(client, name, model_id)
            except BridgeError as exc:
                if exc.code != "not_found":
                    raise
            else:
                raise BridgeError("duplicate_name")
            paths = None
            expected = []
        else:
            paths = _members(client, name, model_id)
            page = client.request("list", name=member, limit=1)
            _ready(page, model_id)
            if page["total"] != 1:
                raise BridgeError("ambiguous_name" if page["total"] else "not_found")
            row = page["objects"][0]
            verify(row["name"] == member and bool(row["path"]))
            path = row["path"]
            args.update(
                other=member, member_path=path, member_type=row["type"], prior=paths
            )
            expected = paths.copy()
            if op == "add_group_member":
                if path in paths:
                    raise BridgeError("duplicate_member")
                expected.append(path)
            else:
                if paths.count(path) != 1:
                    raise BridgeError("member_missing_or_ambiguous")
                expected.remove(path)

        history = client.before(op, {"name": name, "member": member, "paths": paths})
        try:
            _ready(client.request(op, **args), model_id)
            verify(_members(client, name, model_id) == expected)
        except BridgeError as exc:
            exc.details.update(history=history, inspect_before_retry=True)
            raise
        return {
            "model_id": model_id,
            "name": name,
            "member": member,
            "count": len(expected),
            "history": history,
            "verified": True,
        }

    @tool
    def flexsim_create_group(name: Name) -> dict:
        """Create an empty, uniquely named Group. Requires a stopped model at time zero."""
        return edit("create_group", name)

    @tool
    def flexsim_add_group_member(name: Name, member: Name) -> dict:
        """Append an existing top-level object to a Group at time zero. Reject duplicate direct membership."""
        return edit("add_group_member", name, member)

    @tool
    def flexsim_remove_group_member(name: Name, member: Name) -> dict:
        """Remove one direct membership at time zero. Keeps the top-level object and all other memberships."""
        return edit("remove_group_member", name, member)
