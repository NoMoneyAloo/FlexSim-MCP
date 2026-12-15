"""Restricted diagnostics. No user code is evaluated or installed."""

import hashlib
import json
from collections import deque
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from ..client import verify
from ..config import ROOT, RUNTIME
from ..protocol import BridgeError
from ..validation import Name


def register(tool, client):
    @tool
    def flexsim_save_model_as_copy(confirm_change_active_path: Literal[True]) -> dict:
        """Save As to a NEW local .fsm file. Changes active model path and invalidates this binding. Requires explicit user intent."""
        if confirm_change_active_path is not True:
            raise ValueError("Explicit Save As confirmation required")
        before = client.request("status")
        if before.get("bridge_version", 1) < 2:
            raise BridgeError("needs_new_bridge")
        result = client.request("backup")
        file = RUNTIME / result["session"] / result["backup"]
        verify(file.parent == RUNTIME / result["session"] and file.suffix == ".fsm" and file.is_file())
        with file.open("rb") as stream:
            verify(stream.read(11) == b"flexsimtree")
            stream.seek(0)
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        client.explicit = False
        after = client.connect(before["session"], explicit=False)
        verify(
            Path(after["path"]) == file and after["generation"] != before["generation"],
            saved_file=str(file),
        )
        return {
            "file": str(file),
            "sha256": digest,
            "source": before["path"],
            "size": file.stat().st_size,
            "active_path": after["path"],
            "reconnect_required_for_edits": True,
            "generation": after["generation"],
        }

    @tool
    def flexsim_get_script(name: Name, property_name: Name) -> dict:
        """Read a code-valued supported property verbatim, e.g. SendToPort. Does not run code or read triggers."""
        value = client.object(name)["properties"].get(property_name)
        if not isinstance(value, str):
            raise BridgeError("not_a_script_property")
        return {"name": name, "property": property_name, "source": value}

    @tool
    def flexsim_get_errors(limit: Annotated[int, Field(ge=1, le=100)] = 20) -> dict:
        """Return recent MCP/bridge failure codes across sessions. FlexSim compiler and runtime consoles are unsupported."""
        path = ROOT / "logs" / "operations.jsonl"
        events = deque(maxlen=limit)
        if path.exists():
            with path.open(encoding="utf8") as lines:
                for line in lines:
                    try:
                        row = json.loads(line)
                        if row.get("code") != "ok":
                            events.append(row)
                    except ValueError:
                        continue
        return {
            "events": list(events),
            "scope": "local MCP and bridge",
            "compiler": "unsupported",
            "runtime_console": "unsupported",
        }

    @tool
    def flexsim_check_model_flexscript() -> dict:
        """Ask FlexSim to check the current model via fscheckall. Results go to its compiler console only."""
        state = client.request("status")
        if state.get("bridge_version", 1) < 2:
            raise BridgeError("needs_new_bridge")
        result = client.request("check_model")
        return {
            "model_id": result["model_id"],
            "submitted": True,
            "valid": None,
            "diagnostics": "FlexSim Compiler Console only. No programmatic verdict.",
        }
