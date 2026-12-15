"""One pending destructive action per stdio server, also guarded inside the GUI worker."""

import secrets
import time
from typing import Annotated

from pydantic import Field, StrictBool

from ..client import verify
from ..protocol import BridgeError
from ..validation import Name, check_name

Token = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_TTL = 120
_KINDS = {"Source", "Queue", "Processor", "Sink"}


def _identity(response):
    if response.get("bridge_version", 0) < 3:
        raise BridgeError("needs_new_bridge")
    if response["running"] or response["time"] != 0:
        raise BridgeError("removal_requires_reset")
    return response["session"], response["generation"], response["path"]


def _read(client, name, identity):
    """Read the actual object definitions, traversing every page for a clear."""
    rows = []
    while True:
        page = client.request("list", name=name, offset=len(rows), limit=100)
        verify(_identity(page) == identity)
        rows.extend(page["objects"])
        if len(rows) == page["total"]:
            break
        if name or not page["objects"] or len(rows) > page["total"]:
            raise BridgeError("removal_changed")
    if not rows:
        raise BridgeError("not_found")
    if name and (len(rows) != 1 or rows[0]["name"] != name):
        raise BridgeError("ambiguous_name")
    seen = set()
    for row in rows:
        target = check_name(row["name"])
        if target in seen:
            raise BridgeError("ambiguous_name")
        seen.add(target)
        if row["type"] not in _KINDS:
            raise BridgeError("unsupported_object")
        if row["inputs"] or row["outputs"]:
            raise BridgeError("connected_object")
    return rows


def register(tool, client):
    # The server serializes synchronous tools with client.lock.
    pending = None

    @tool
    def flexsim_preview_removal(name: Name | None = None) -> dict:
        """Preview deleting one empty disconnected object, or ALL eligible objects if name is omitted.
        Requires explicit connection, time zero, no pending events and a stopped model. No reset or deletion is performed.
        Show scope and names to the user. A new preview invalidates the previous token.
        """
        nonlocal pending
        pending = None
        if not client.explicit:
            raise BridgeError("connect_required")
        target = check_name(name) if name is not None else ""
        scope = "one" if target else "all"
        state = client.request("status")
        identity = _identity(state)
        ticket = secrets.token_hex(32)
        deadline = time.monotonic() + _TTL
        preview = client.request(
            "preview_remove", name=target, key=scope, ticket=ticket
        )
        verify(_identity(preview) == identity)
        rows = _read(client, target, identity)
        verify(
            preview["targets"]
            == [[r["name"], r["type"], r["path"], *r["position"]] for r in rows]
        )
        if time.monotonic() >= deadline:
            raise BridgeError("confirmation_expired")
        token = secrets.token_hex(32)
        pending = (token, ticket, deadline, identity, target, rows, preview["tables"])
        return {
            "model_id": state["model_id"],
            "path": state["path"],
            "scope": scope,
            "targets": [
                {k: r[k] for k in ("name", "type", "path", "position")} for r in rows
            ],
            "preserved_tables": preview["tables"],
            "confirmation_token": token,
            "expires_in_seconds": max(0, int(deadline - time.monotonic())),
            "warning": "刪除後無自動復原。請核對模型、範圍與名稱，取得明確確認後才可執行。",
        }

    def commit(target, token, confirm):
        nonlocal pending
        if confirm is not True:
            raise BridgeError("confirmation_required")
        if pending is None or not secrets.compare_digest(pending[0], token):
            raise BridgeError("invalid_confirmation")
        _, ticket, deadline, identity, expected, rows, tables = pending
        pending = None  # Consume before any I/O. Never reissue on timeout or failed verification.
        if expected != target:
            raise BridgeError("invalid_removal_scope")
        if time.monotonic() >= deadline:
            raise BridgeError("confirmation_expired")
        if not client.explicit:
            raise BridgeError("connect_required")
        if _identity(client.request("status")) != identity:
            raise BridgeError("model_changed")
        if _read(client, target, identity) != rows:
            raise BridgeError("removal_changed")
        history = client.before("delete_object" if target else "clear_model", rows)
        if time.monotonic() >= deadline:
            raise BridgeError("confirmation_expired")
        names = [row["name"] for row in rows]
        try:
            reply = client.request(
                "remove",
                name=target,
                key="one" if target else "all",
                ticket=ticket,
                confirmed=1,
            )
            verify(_identity(reply) == identity and reply["removed"] == names)
            if target:
                try:
                    client.object(target)
                except BridgeError as exc:
                    if exc.code != "not_found":
                        raise
                else:
                    verify(False, unexpected_object=target)
            else:
                page = client.request("list", limit=1)
                verify(
                    _identity(page) == identity
                    and page["total"] == 0
                    and not page["objects"]
                )
            remaining = client.request("tables")
            verify(_identity(remaining) == identity and remaining["tables"] == tables)
        except BridgeError as exc:
            exc.details.update(history=history, inspect_before_retry=True)
            raise
        return {
            "model_id": reply["model_id"],
            "removed": names,
            "preserved_tables": tables,
            "history": history,
            "verified": True,
        }

    @tool
    def flexsim_delete_object(
        name: Name, confirmation_token: Token, confirm: StrictBool
    ) -> dict:
        """Delete one previewed empty disconnected object after explicit user confirmation.
        Requires the matching one-use preview token and confirm=true. Irreversible. No automatic reset.
        """
        return commit(check_name(name), confirmation_token, confirm)

    @tool
    def flexsim_clear_model(confirmation_token: Token, confirm: StrictBool) -> dict:
        """Delete all previewed top-level objects with explicit user confirmation and confirm=true.
        Refuses connected, occupied or unsupported objects. Keeps Tools, floor and tables.
        Requires the one-use token from a preview without a name. No automatic reset or undo.
        """
        return commit("", confirmation_token, confirm)
