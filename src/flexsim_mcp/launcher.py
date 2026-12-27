"""Start one visible FlexSim GUI with a private embedded worker, or diagnose."""

import argparse
import importlib.metadata
import json
import os
import subprocess
import sys
import time
import tomllib
import uuid
from pathlib import Path

import psutil

from .config import ROOT, RUNTIME, installation
from .protocol import BridgeError, exchange, instances, private_folder
from .validation import CLASS_PATHS


def bridge_source(name):
    """Assemble only packaged code, before any runtime request is received."""

    def source(filename):
        return (ROOT / "bridge" / filename).read_text(encoding="utf-8")

    code = source(name)
    if name == "worker.fs":
        fragments = (
            "geometry",
            "layout",
            "scripts",
            "resource_names",
            "flow_build",
            "flow_edit",
            "group_edit",
            "list_edit",
            "inspection",
            "library",
            "schedule",
            "job_shop",
            "removal",
            "agv",
        )
        code = code.replace(
            "    // @operations", "\n".join(source(op + ".fs") for op in fragments)
        )
        code = code.replace("            // @flow_links", source("flow_links.fs"))
        for marker, field, values in (
            ("__CREATE_KEYS__", "cls", CLASS_PATHS),
            ("__MOVE_PATHS__", "libPath", CLASS_PATHS.values()),
        ):
            allowed = " ||\n            ".join(
                f"{field}=={json.dumps(key)}" for key in values
            )
            code = code.replace(marker, allowed)
    # Expand the same guard for standalone inspection and the assembled worker.
    if "// @flow_labels" in code:
        code = code.replace("// @flow_labels", source("flow_labels.fs"))
    return code


def start(model=None, *, headless=False):
    info = installation()
    args = [info["exe"]]
    if model:
        source = Path(model).resolve(strict=True)
        if source.suffix.lower() != ".fsm" or not source.is_file():
            raise ValueError("只接受已存在的 .fsm 模型")
        args.append(str(source))
    session = uuid.uuid4().hex
    folder = RUNTIME / session
    private_folder(folder)
    for name in ("worker.fs", "bootstrap.fs"):
        src = bridge_source(name)
        src = src.replace("__SESSION__", session).replace(
            "__FOLDER__", folder.as_posix()
        )
        (folder / name).write_text(src, encoding="utf-8")
    mode = "nogui_disablemsg_runscript" if headless else "runscript"
    args.extend(["/maintenance", mode, "/scriptpath", str(folder / "bootstrap.fs")])
    p = subprocess.Popen(args, cwd=Path(args[0]).parent, close_fds=True)
    info.update(
        instance_id=session, pid=p.pid, created=psutil.Process(p.pid).create_time()
    )
    (folder / "instance.json").write_text(json.dumps(info), encoding="utf-8")
    for _ in range(180):
        if (
            (folder / "ready.txt").exists()
            or (folder / "error.txt").exists()
            or p.poll() is not None
        ):
            break
        time.sleep(0.25)
    if not (folder / "ready.txt").exists():
        raise BridgeError(
            "startup_failed", "Bridge 未啟動，請確認授權視窗、ticker 及啟動路徑"
        )
    return info | {"status": exchange(info, 0, "hello", {})}


def doctor():
    from .server import mcp
    from .tools.system import running_processes

    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    config = home / "config.toml"
    settings = (
        tomllib.loads(config.read_text(encoding="utf-8-sig")) if config.exists() else {}
    )
    configured = settings.get("mcp_servers", {}).get("flexsim", {})
    skill = Path.home() / ".agents/skills/flexsim/SKILL.md"
    import asyncio

    report = {
        "python": sys.executable,
        "sdk": importlib.metadata.version("mcp"),
        "tools": len(asyncio.run(mcp.list_tools())),
        "installation": installation(),
        "skill": skill.is_file()
        and skill.read_bytes() == (ROOT / "skills/flexsim/SKILL.md").read_bytes(),
        "registered": configured.get("args") == [str(ROOT / "run.py")]
        and Path(configured.get("command", "")) == Path(sys.executable),
        "processes": running_processes(),
        "instances": [],
    }
    for info in instances():
        try:
            data = exchange(info, 0, "hello", {})
        except BridgeError as exc:
            data = {"error": exc.code}
        report["instances"].append(info | data)
    if not report["instances"]:
        report["offline"] = "開啟桌面 FlexSim MCP 2027 捷徑，再建立或開啟模型。"
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("start", "doctor"))
    parser.add_argument("model", nargs="?")
    args = parser.parse_args()
    try:
        result = start(args.model) if args.command == "start" else doctor()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.command == "doctor":
            return int(
                not result["registered"]
                or not result["skill"]
                or any(x.get("error") for x in result["instances"])
            )
        return 0
    except (OSError, ValueError, BridgeError, psutil.Error) as exc:
        print(str(exc), file=sys.stderr)
        return 1
