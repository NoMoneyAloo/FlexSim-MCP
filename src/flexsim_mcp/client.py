"""One binding per stdio process. Never retry a mutation after losing its answer."""

import json
import threading
import time
from pathlib import Path
from uuid import uuid4

from .config import RUNTIME
from .protocol import BridgeError, exchange, instances


def verify(condition, **details):
    if not condition:
        raise BridgeError(
            "verification_failed", "回讀不一致，請檢查模型，勿直接重試。", **details
        )


V10_READ = {"geometry", "layout_read", "storage_contents"}
V10_WRITE = {"layout_set", "guideway_create"}
V8_READ = {"list_scripts", "read_script"}
V8_WRITE = {"preview_script", "write_script"}
V7_WRITE = {
    "create_process_flow",
    "delete_process_flow",
    "delete_process_flow_activity",
    "disconnect_process_flow_activities",
    "reconnect_process_flow_activities",
}
V6_WRITE = {"create_process_flow_activity", "connect_process_flow_activities"}
V5_WRITE = {
    "create_global_list",
    "rename_global_list",
    "rename_group",
    "set_model_parameter",
    "create_group",
    "add_group_member",
    "remove_group_member",
    "push_list_entry",
    "remove_list_entry",
    "rename_process_flow",
    "rename_process_flow_node",
    "set_process_flow_delay",
    "swap_process_flow_outputs",
}
V4_READ = {"inspect_parameters", "inspect_groups", "inspect_lists", "inspect_flows"}
V3_READ = {"library", "preview_remove", "get_schedule", "agv_status"}
V3_WRITE = {"remove", "set_schedule", "arrival_mode", "job_shop", "agv_grid"}


def _requires_flow_labels(op, params):
    # Older Bridges silently interpret a label-based Decide as a fixed port.
    if op == "create_process_flow_activity":
        fields = {"label_name", "label_value", "decision_label", "decision_value"}
        return params.get("key") == "AssignLabels" or not fields.isdisjoint(params)
    if op in V6_WRITE or op in V7_WRITE or op == "rename_process_flow_node":
        return any(
            params.get(field) == "AssignLabels"
            for field in ("node_type", "source_type", "target_type", "new_target_type")
        )
    return False


class Client:
    def __init__(self):
        self.lock = threading.RLock()
        self.info = None
        self.version = 0
        self.generation = None
        self.explicit = False
        self.target = None

    def connect(self, instance_id, *, explicit=True):
        self.explicit = False
        self.info = self.generation = self.target = None
        self.version = 0
        choices = [
            x for x in instances() if not instance_id or x["instance_id"] == instance_id
        ]
        if len(choices) != 1:
            raise BridgeError(
                "select_instance" if choices else "no_bridge",
                "請用 flexsim_list_instances 確認唯一的目標。未載入 Bridge 請用桌面 FlexSim MCP 2027 捷徑。",
            )
        state = exchange(choices[0], 0, "hello", {})
        self.info = choices[0]
        self.generation = state["generation"]
        self.version = state.get("bridge_version", 1)
        self.explicit = explicit
        self.target = None
        return self.info | self.describe(state)

    @staticmethod
    def describe(data):
        data = dict(data)
        data.pop("error", None)
        data["model_name"] = Path(data["path"]).name if data["path"] else "Untitled"
        data["model_id"] = f"{data['session']}:{data['generation']}"
        data["state"] = (
            "running" if data["running"] else ("stopped" if data["time"] else "ready")
        )
        return data

    def request(self, op, **params):
        with self.lock:
            mutation = op not in V10_READ | V8_READ | V4_READ | V3_READ and op not in (
                "status",
                "list",
                "stats",
                "tables",
                "read_table",
            )
            if mutation and not self.explicit:
                raise BridgeError(
                    "connect_required", "請先以 instance_id 明確選取要修改的模型。"
                )
            if not self.info:
                self.connect(None, explicit=False)
            if (
                (
                    self.version < 11
                    and op == "layout_set"
                    and any(
                        set(entry.get("storage") or {}) & {"depth", "slots_per_bay"}
                        for entry in params.get("items", [])
                    )
                )
                or (self.version < 10 and op in V10_READ | V10_WRITE)
                or (self.version < 9 and _requires_flow_labels(op, params))
                or (self.version < 8 and op in V8_READ | V8_WRITE)
                or (self.version < 7 and op in V7_WRITE)
                or (self.version < 6 and op in V6_WRITE)
                or (self.version < 5 and op in V5_WRITE)
                or (self.version < 4 and op in V4_READ)
                or (self.version < 3 and op in V3_READ | V3_WRITE)
            ):
                raise BridgeError(
                    "needs_new_bridge",
                    "請以新版 start.bat 開啟新視窗，再指定新執行個體。",
                )
            try:
                return self.describe(exchange(self.info, self.generation, op, params))
            except BridgeError as exc:
                if exc.code in ("model_changed", "instance_closed", "timeout"):
                    self.explicit = False
                raise

    def object(self, name):
        result = self.request("list", name=name)
        if result["total"] != 1:
            raise BridgeError("not_found")
        return result["objects"][0]

    def before(self, action, previous):
        if not self.explicit:
            raise BridgeError("connect_required")
        # Protected session directory. No user-controlled filenames or overwrite.
        directory = RUNTIME / self.info["instance_id"] / "history"
        directory.mkdir(exist_ok=True)
        path = directory / (uuid4().hex + ".json")
        with path.open("x", encoding="utf-8") as f:
            json.dump(
                {
                    "time": time.time(),
                    "generation": self.generation,
                    "action": action,
                    "previous": previous,
                },
                f,
                ensure_ascii=False,
                allow_nan=False,
            )
        return str(path)
