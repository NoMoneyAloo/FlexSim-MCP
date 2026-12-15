"""Test no-file startup, re-opening a verified line copy and IPC shutdown. Dedicated session only."""

import asyncio
import json
import shutil
import sys
import time
from pathlib import Path
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from flexsim_mcp import launcher
from flexsim_mcp.config import RUNTIME
from flexsim_mcp.protocol import alive, exchange


async def exercise(info, copy):
    args = StdioServerParameters(command=sys.executable, args=[str(ROOT / "run.py")], cwd=ROOT)
    async with stdio_client(args) as (r, w), ClientSession(r, w) as client:
        await client.initialize()

        async def call(op, **kwargs):
            response = await client.call_tool("flexsim_" + op, kwargs)
            body = response.structuredContent
            print(op, (body or {}).get("error"), flush=True)
            if not body or not body["ok"]:
                raise RuntimeError(str(response.content)[:300])
            return body["data"]

        state = await call("connect", instance_id=info["instance_id"])
        assert Path(state["path"]) == copy and not state["running"]
        page = await call("list_objects")
        rows = page["objects"]
        assert len(rows) == 6 and len((await call("get_connections"))["connections"]) == 5
        assert [r["properties"]["ProcessTime"] for r in rows[2:5]] == [10, 15, 12]
        print("reopened", state["path"], state["time"], [x["name"] for x in rows], flush=True)
        await call("reset")
        new = "重啟 測試"
        await call("create_object", name=new, object_type="Queue", x=2, y=4)
        row = await call("move_object", name=new, x=3, y=7, z=0)
        assert row["position"] == [3, 7, 0]
        await call("connect_objects", source=new, target="Sink1")
        assert (await call("list_ports", name=new))["outputs"] == [[1, "Sink1", 2]]
        await call("disconnect_objects", source=new, target="Sink1")
        assert (await call("list_ports", name=new))["outputs"] == []
        state = await call("set_stop_time", time=300)
        assert state["stop_time"] == 300
        print("PASS reopened line, single object, move, connect/disconnect, stop time", flush=True)


def main():
    source = ROOT / "logs/實機 驗收/MCP_Validated.fsm"
    if not source.exists():
        raise ValueError("Dedicated MCP_Validated.fsm missing")
    d = ROOT / "logs" / ("daily_" + uuid4().hex)
    (d / "bridge").mkdir(parents=True)
    copy = d / "MCP_Reuse.fsm"
    shutil.copyfile(source, copy)
    worker = (ROOT / "bridge/worker.fs").read_text("utf8")
    # Two test-only signals with hard-coded targets. Never part of production worker.
    target = json.dumps(str(copy))
    flags = r"""
if(fileexists(folder+"close.test") && currentfile()==__PATH__ && !getrunstate()){
    setticker(0);
    cmdexit();
    return 0;
}
if(fileexists(folder+"open.test") && currentfile()=="" && Model.time==0 && model().subnodes.length<=2){
    cmdloadbyextension(__PATH__,1);
    return 0;
}
""".replace("__PATH__", target)
    key = 'string folder = "__FOLDER__/";'
    assert worker.count(key) == 1
    (d / "bridge/worker.fs").write_text(worker.replace(key, key + flags), encoding="utf8")
    shutil.copyfile(ROOT / "bridge/bootstrap.fs", d / "bridge/bootstrap.fs")
    launcher.ROOT = d
    try:
        info = launcher.start()
    finally:
        launcher.ROOT = ROOT
    print("no-file startup", json.dumps(info), flush=True)
    assert not info["status"]["path"]
    folder = RUNTIME / info["instance_id"]
    (folder / "open.test").touch()
    time.sleep(2)
    (folder / "open.test").unlink()
    changed = exchange(info, 0, "hello", {})
    print("switched", json.dumps(changed), flush=True)
    assert Path(changed["path"]) == copy
    asyncio.run(exercise(info, copy))
    (folder / "close.test").touch()
    for _ in range(60):
        if not alive(info):
            break
        time.sleep(0.2)
    print("test process ended", not alive(info), flush=True)


if __name__ == "__main__":
    main()
