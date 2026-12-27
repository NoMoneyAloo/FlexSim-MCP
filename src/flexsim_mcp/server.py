"""MCP transport and response envelope. Never write non-protocol output to stdout."""

import asyncio
import functools
import inspect
import json
import logging
import time
from uuid import uuid4

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .client import Client
from .config import ROOT
from .protocol import BridgeError
from .tools import (
    connections,
    diagnostics,
    flow_build,
    flow_edit,
    geometry,
    group_edit,
    inspection,
    labels,
    layout,
    list_edit,
    model,
    objects,
    parameter_edit,
    removal,
    resource_names,
    scenarios,
    schedules,
    scripts,
    simulation,
    statistics,
    system,
    tables,
)

mcp = FastMCP(
    "flexsim",
    log_level="WARNING",
    instructions=(
        "Use flexsim_list_instances and flexsim_connect(instance_id), inspect model and ports before editing. "
        "All times are model units. Check ok and error. Never replay an uncertain mutation."
    ),
)
client = Client()


def audit(record):
    try:
        directory = ROOT / "logs"
        directory.mkdir(exist_ok=True)
        with (directory / "operations.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except OSError:
        logging.getLogger(__name__).warning("Could not write operation log")


def tool(func):
    def sync(args, kwargs):
        with client.lock:
            return func(*args, **kwargs)

    @functools.wraps(func)
    async def invoke(*args, **kwargs):
        uid = uuid4().hex
        started = time.time()
        try:
            if inspect.iscoroutinefunction(func):
                data = await func(*args, **kwargs)
            else:
                data = await asyncio.to_thread(sync, args, kwargs)
            result = {"ok": True, "data": data, "error": None}
        except BridgeError as exc:
            result = {
                "ok": False,
                "error": {"code": exc.code, "message": str(exc), **exc.details},
            }
        except Exception as exc:  # noqa: BLE001 - isolate tool failures at the stdio boundary
            result = {
                "ok": False,
                "error": {
                    "code": "invalid_input"
                    if isinstance(exc, ValueError)
                    else "tool_error",
                    "message": str(exc),
                },
            }
        audit(
            {
                "operation_id": uid,
                "started": started,
                "duration": time.time() - started,
                "tool": func.__name__,
                "code": (result["error"] or {}).get("code", "ok"),
                "pid": (client.info or {}).get("pid"),
                "generation": client.generation,
            }
        )
        return {"operation_id": uid, **result}

    invoke.__signature__ = inspect.signature(func).replace(
        return_annotation=dict[str, object]
    )
    action = func.__name__.removeprefix("flexsim_")
    reads = action.startswith(("get_", "list_", "find_")) or action in {
        "ping",
        "preview_removal",
        "validate_model",
        "analyze_bottleneck",
        "wait_until_finished",
    }
    additive = action.startswith(("create_", "export_")) or action in {
        "connect",
        "reconnect",
        "connect_objects",
        "connect_sequence",
    }
    hints = ToolAnnotations(
        readOnlyHint=reads,
        destructiveHint=not (reads or additive),
        idempotentHint=reads,
        openWorldHint=action
        in {
            "set_script",
            "restore_script",
            "push_list_entry",
            "remove_list_entry",
            "set_model_parameter",
            "run",
            "run_until",
            "reset",
            "stop",
            "pause",
        },
    )
    mcp.add_tool(invoke, annotations=hints, structured_output=True)
    return func


for module in (
    system,
    inspection,
    resource_names,
    parameter_edit,
    group_edit,
    list_edit,
    flow_build,
    flow_edit,
    model,
    objects,
    removal,
    scenarios,
    schedules,
    scripts,
    connections,
    labels,
    geometry,
    layout,
    simulation,
    statistics,
    tables,
    diagnostics,
):
    module.register(tool, client)
