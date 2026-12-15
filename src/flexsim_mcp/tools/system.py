import psutil

from ..config import installation
from ..protocol import BridgeError, exchange, instances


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
                rows.append(info | client.describe(exchange(info, 0, "hello", {}, timeout=2)))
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
        return {
            "classes": ["Source", "Queue", "Processor", "Sink"],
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
                "delete_object",
                "center_port",
                "unbridged_attach",
            ],
        }
