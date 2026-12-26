import psutil

from ..client import V5_WRITE
from ..config import installation
from ..protocol import BridgeError, exchange, instances
from ..validation import BASE_KINDS, CLASS_PATHS


def running_processes():
    result = []
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if (p.info["name"] or "").lower() == "flexsim.exe" and not any(
                a.startswith("--type=") for a in p.cmdline()
            ):
                result.append({"pid": p.pid, "exe": p.exe()})
        except (psutil.Error, OSError):
            pass
    return result


def register(tool, client):
    @tool
    def flexsim_list_instances() -> dict:
        """Discover running processes and bridge-enabled sessions. Match the model path before connecting."""
        rows = []
        for info in instances():
            try:
                rows.append(
                    info | client.describe(exchange(info, 0, "hello", {}, timeout=2))
                )
            except BridgeError as exc:
                rows.append(info | {"error": exc.code})
        return {"processes": running_processes(), "instances": rows}

    @tool
    def flexsim_connect(instance_id: str) -> dict:
        """Explicitly bind this client to one live instance_id returned by list_instances."""
        if not instance_id:
            raise ValueError("instance_id required")
        return client.connect(instance_id)

    @tool
    def flexsim_reconnect(instance_id: str) -> dict:
        """Re-read and bind the identified active model. Does not replay any previous request."""
        return flexsim_connect(instance_id)

    @tool
    def flexsim_ping() -> dict:
        """Check IPC round trip and read the current model and time."""
        return client.request("status")

    @tool
    def flexsim_get_version() -> dict:
        """Read installed FlexSim build and executable from Windows registration."""
        return installation()

    @tool
    def flexsim_get_status() -> dict:
        """Read live model, time, units, run flag, warm-up and stop times."""
        return client.request("status")

    @tool
    def flexsim_get_capabilities() -> dict:
        """Read supported operations and safety boundaries for this bridge build."""
        state = client.request("status") if client.info else {}
        version = state.get("bridge_version", 1) if state else None
        extended = version is not None and version >= 2
        recipes = version is not None and version >= 3
        return {
            "classes": list(CLASS_PATHS if recipes else BASE_KINDS),
            "server_build": "0.3.1",
            "resource_edits": sorted(V5_WRITE)
            if version is not None and version >= 5
            else [],
            "resource_edit_limits": {
                "requires_stopped": True,
                "time_zero_except_list_entries": True,
                "list_entries": "global General, no fields or pending backorders",
                "parameters": "stored numbers, integers and booleans only",
                "process_flow": "rename, constant Delay and two-output Decide order",
            }
            if version is not None and version >= 5
            else {},
            "model_inspection": version is not None and version >= 4,
            "inspection_scopes": (
                ["model_parameters", "global_lists", "groups", "process_flows"]
                if version is not None and version >= 4
                else []
            ),
            "bridge_build": state.get("bridge_build"),
            "library": recipes,
            "arrival_schedule": recipes,
            "job_shop": recipes,
            "agv_grid_5x4": recipes,
            "event_count": recipes,
            "core_classes": list(BASE_KINDS),
            "delete_object": recipes,
            "clear_model": recipes,
            "removal_scope": "preview, confirm, disconnected empty core objects at t=0 only"
            if recipes
            else None,
            "scope": "top-level 3D",
            "bridge_version": version,
            "global_tables": extended,
            "save_as_new_file": extended,
            "check_model_to_console": extended,
            "csv": extended,
            "flow_ports": True,
            "numeric_properties": True,
            "scalar_labels": True,
            "simulation": True,
            "statistics": True,
            "requires_explicit_connect_for_edits": True,
            "unsupported": [
                "arbitrary_flexscript",
                "trigger_edit",
                "compiler_console",
                *(
                    []
                    if recipes
                    else [
                        "delete_object",
                        "clear_model",
                        "arrival_schedule",
                        "job_shop",
                        "agv_grid",
                        "library",
                    ]
                ),
                "center_port",
                "unbridged_attach",
            ],
        }
