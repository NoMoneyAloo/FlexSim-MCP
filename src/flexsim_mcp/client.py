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
        raise BridgeError("verification_failed", "回讀不一致，請檢查模型，勿直接重試。", **details)


class Client:
    def __init__(self):
        self.lock = threading.RLock()
        self.info = None
        self.generation = None
        self.explicit = False
        self.target = None

    def connect(self, instance_id, *, explicit=True):
        self.explicit = False
        self.info = self.generation = self.target = None
        choices = [x for x in instances() if not instance_id or x["instance_id"] == instance_id]
        if len(choices) != 1:
            raise BridgeError(
                "select_instance" if choices else "no_bridge",
                "請用 flexsim_list_instances 確認唯一的目標。未載入 Bridge 請用桌面 FlexSim MCP 2027 捷徑。",
            )
        state = exchange(choices[0], 0, "hello", {})
        self.info = choices[0]
        self.generation = state["generation"]
        self.explicit = explicit
        self.target = None
        return self.info | self.describe(state)

    @staticmethod
    def describe(data):
        data = dict(data)
        data.pop("error", None)
        data["model_name"] = Path(data["path"]).name if data["path"] else "Untitled"
        data["model_id"] = f"{data['session']}:{data['generation']}"
        data["state"] = "running" if data["running"] else ("stopped" if data["time"] else "ready")
        return data

    def request(self, op, **params):
        with self.lock:
            mutation = op not in ("status", "list", "stats", "tables", "read_table")
            if mutation and not self.explicit:
                raise BridgeError("connect_required", "請先以 instance_id 明確選取要修改的模型。")
            if not self.info:
                self.connect(None, explicit=False)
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
