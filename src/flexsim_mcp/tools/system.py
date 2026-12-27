import psutil

from ..client import V5_WRITE, V6_WRITE, V7_WRITE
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
        build = version is not None and version >= 6
        graph = version is not None and version >= 7
        scripting = version is not None and version >= 8
        token_labels = version is not None and version >= 9
        edits = set(V5_WRITE) if version is not None and version >= 5 else set()
        activities = []
        if build:
            edits.update(V6_WRITE)
            activities.extend(["InterArrivalSource", "Delay", "Sink"])
        if graph:
            edits.update(V7_WRITE)
            activities.append("Decide")
        if scripting:
            activities.append("CustomCode")
        if token_labels:
            activities.append("AssignLabels")
        return {
            "classes": list(CLASS_PATHS if recipes else BASE_KINDS),
            "server_build": "0.4.0",
            "rack_dimensions": version is not None and version >= 11,
            "geometry": version is not None and version >= 10,
            "storage_contents": version is not None and version >= 10,
            "storage_grid": version is not None and version >= 10,
            "layout": version is not None and version >= 10,
            "guideways": version is not None and version >= 10,
            "script_edit": scripting,
            "script_tools": [
                "list_scripts",
                "get_script",
                "preview_script",
                "set_script",
                "restore_script",
            ]
            if scripting
            else [],
            "script_limits": {
                "scope": "listed leaf fields in Process Flow and supported top-level objects",
                "requires": "stopped at time zero, one reviewed preview, explicit confirmation",
                "validation": "isolated syntax preflight, not runtime behavior",
                "triggers": (
                    "Source, Queue, Processor, Sink and TaskExecuter OnReset; list exact fields first"
                    if version >= 10
                    else "Source, Queue, Processor, Sink; list exact fields first"
                ),
                "restore": "history ID in same session and model generation",
                "preview_seconds": 600,
            }
            if scripting
            else None,
            "flow_build": build,
            "flow_graph": graph,
            "flow_assign_labels": token_labels,
            "flow_label_decision": token_labels,
            "flow_activity_types": activities,
            "resource_edits": sorted(edits),
            "resource_edit_limits": {
                "requires_stopped": True,
                "time_zero_except_list_entries": True,
                "list_entries": "global General, no fields or pending backorders",
                "parameters": "stored numbers, integers and booleans only",
                "process_flow": "rename, constant Delay and two-output Decide order",
                "flow_creation": "General only" if graph else None,
                "flow_removal": "confirmed empty General flow or disconnected supported activity"
                if graph
                else None,
                "flow_branch": "two Decide ports, fixed, model-time switch or numeric Token label equality"
                if token_labels
                else "two Decide ports, fixed or model-time switch"
                if graph
                else None,
                "flow_assign_labels": "one managed Token label, ASCII identifier up to 64 characters excluding Token members, constant number from -1e12 to 1e12"
                if token_labels
                else None,
                "flow_connections": "stacked or plain ports, merges, disconnect and redirect; no cycles"
                if graph
                else "linear chains, stacked or plain connector"
                if version >= 6
                else None,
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
                *([] if scripting else ["trigger_edit"]),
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
