"""Run only with two NEW, exclusively owned blank copies. Never attach to a user's FlexSim session."""

import argparse
import json
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from flexsim_mcp import launcher
from flexsim_mcp.client import Client
from flexsim_mcp.config import RUNTIME
from flexsim_mcp.protocol import BridgeError, alive, exchange


def check_failure(fn, expected):
    try:
        fn()
    except BridgeError as exc:
        assert exc.code == expected, exc
        print("checked", exc.code, flush=True)
    else:
        raise RuntimeError(f"Expected {expected}")


def test_switch(template):
    import shutil
    from uuid import uuid4

    if (
        not template.is_file()
        or template.suffix.lower() != ".fsm"
        or not template.name.startswith("MCP_")
    ):
        raise ValueError("Provide the path of the blank MCP_*.fsm test template.")
    directory = ROOT / "logs" / ("restart_" + uuid4().hex)
    directory.mkdir(parents=True)
    a, b = directory / "MCP_First.fsm", directory / "MCP_Second.fsm"
    shutil.copyfile(template, a)
    shutil.copyfile(template, b)
    # An isolated bootstrap adds two local test signals OUTSIDE the public MCP protocol.
    # Exact paths and a blank-model test protect unrelated or edited sessions.
    src = (ROOT / "bridge" / "worker.fs").read_text("utf8")
    gate = r"""
if(!getrunstate() && model().subnodes.length==2 && Model.time==0){
    if(currentfile()==__FIRST__ && fileexists(folder+"offline.test"))return 0;
    if(currentfile()==__FIRST__ && fileexists(folder+"switch.test")){
        cmdloadbyextension(__SECOND__,1);
        return 0;
    }
    if(currentfile()==__SECOND__ && fileexists(folder+"close.test")){
        setticker(0);
        cmdexit();
        return 0;
    }
}
""".replace("__FIRST__", json.dumps(str(a))).replace("__SECOND__", json.dumps(str(b)))
    marker = 'string folder = "__FOLDER__/";'
    assert src.count(marker) == 1
    with TemporaryDirectory(dir=directory) as temp:
        special = Path(temp) / "bridge"
        special.mkdir()
        (special / "worker.fs").write_text(src.replace(marker, marker + gate), encoding="utf8")
        shutil.copyfile(ROOT / "bridge" / "bootstrap.fs", special / "bootstrap.fs")
        launcher.ROOT = special.parent
        try:
            instance = launcher.start(a)
        finally:
            launcher.ROOT = ROOT
    c = Client()
    info = c.connect(instance["instance_id"])
    print(json.dumps(info), flush=True)
    assert Path(info["path"]) == a and c.request("list")["total"] == 0
    folder = RUNTIME / info["session"]
    # Leave FlexSim alive but make the test worker stop consuming IPC.
    (folder / "offline.test").touch()
    check_failure(lambda: c.request("create", name="TimedOut", kind="Queue", x=0, y=0, z=0), "timeout")
    (folder / "offline.test").unlink()
    assert not c.explicit
    c.connect(info["session"])
    assert c.request("list")["total"] == 0
    (folder / "switch.test").touch()
    time.sleep(2)
    changed = exchange(c.info, 0, "hello", {})
    print(json.dumps(changed), flush=True)
    assert Path(changed["path"]) == b and changed["generation"] != info["generation"]
    check_failure(
        lambda: c.request("create", name="ShouldNeverExist", kind="Queue", x=0, y=0, z=0),
        "model_changed",
    )
    c.connect(info["session"])
    assert c.request("list")["total"] == 0
    (folder / "close.test").touch()
    for _ in range(80):
        if not alive(c.info):
            break
        time.sleep(0.2)
    check_failure(lambda: c.request("status"), "instance_closed")
    print("PASS model switch, stale write rejected, reconnect, exit", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--blank-template", type=Path, required=True)
    test_switch(parser.parse_args().blank_template)
