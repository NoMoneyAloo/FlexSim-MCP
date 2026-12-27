"""Build, save, reopen and simulate a chain in a trusted Process Flow copy."""

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import traceback
from contextlib import asynccontextmanager, contextmanager
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

_root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_root / leaf) for leaf in ("tests/e2e", "scripts", "src")]
from check_codex import AppServer, codex_exe
from inspection import ROOT, check, digest, pages

from flexsim_mcp import launcher
from flexsim_mcp.config import RUNTIME
from flexsim_mcp.protocol import alive, private_folder

CREATE = "create_process_flow_activity"
CONNECT = "connect_process_flow_activities"
SPECS = (
    ("InterArrivalSource", {"inter_arrival_time": 10, "arrival_at_time_zero": True}),
    ("Delay", {"delay": 2}),
    ("Delay", {"delay": 2}),
    ("Sink", {}),
)


@contextmanager
def owned_model(model):
    children = []
    spawn = subprocess.Popen

    def track(cmd, **kwargs):
        check(
            not children
            and Path(cmd[1]) == model
            and "nogui_disablemsg_runscript" in cmd,
            "unexpected FlexSim launch",
        )
        child = spawn(cmd, **kwargs)
        children.append(child)
        return child

    try:
        with patch.object(launcher.subprocess, "Popen", track):
            state = launcher.start(model, headless=True)
        check(len(children) == 1 and state["pid"] == children[0].pid, "wrong child")
        yield state, children[0]
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
                child.wait(10)


@asynccontextmanager
async def transport(codex):
    if not codex:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-I", "-B", "-X", "utf8", str(ROOT / "run.py")],
            cwd=ROOT,
        )
        async with stdio_client(params) as (r, w), ClientSession(r, w) as client:
            await client.initialize()

            async def request(op, args):
                reply = await client.call_tool("flexsim_" + op, args)
                body = reply.structuredContent
                check(body and not reply.isError, f"invalid MCP response for {op}")
                check(body.get("ok") is True, f"{op} failed {body.get('error')}")
                return body["data"]

            yield request
        return

    proc = await asyncio.create_subprocess_exec(
        codex_exe(),
        "app-server",
        "--stdio",
        cwd=ROOT,
        limit=16 * 1024 * 1024,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        app = AppServer(proc)
        await app.request(
            "initialize",
            {
                "clientInfo": {"name": "flexsim_flow_build", "version": "1.0.0"},
                "capabilities": {"experimentalApi": True, "explicitGatewayOauth": True},
            },
        )
        await app.send({"method": "initialized"})
        thread = await app.request(
            "thread/start",
            {
                "cwd": str(ROOT),
                "ephemeral": True,
                "sandbox": "read-only",
            },
        )
        tid = thread["thread"]["id"]
        tools = await app.catalog(tid)
        check(
            all("flexsim_" + op in tools for op in (CREATE, CONNECT)),
            "stale Codex tools",
        )
        yield lambda op, args: app.read(tid, "flexsim_" + op, args)
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.communicate(), timeout=5)
        except TimeoutError:
            if proc.returncode is None:
                proc.kill()
            await proc.wait()


async def build(call, name, read, spaced):
    original = await read()
    prefix = "Trial_" + uuid4().hex[:10] + "_"
    added = []
    for i, (kind, settings) in enumerate(SPECS):
        label = prefix + str(i)
        data = await call(
            CREATE,
            name=name,
            activity_type=kind,
            activity_name=label,
            x=2000,
            y=100 + (100 if spaced else 20) * i,
            **settings,
        )
        node = data["node"]
        check(
            node["name"] == label and node["type"] == kind and not node["edges"],
            "unexpected activity",
        )
        check(all(node[k] == v for k, v in settings.items()), "wrong activity settings")
        added.append(node)
    check(await read() == original + added, "initial graph changed")
    for source, target in pairwise(added):
        await call(
            CONNECT,
            name=name,
            source_id=source["id"],
            target_id=target["id"],
            expected_source=source["name"],
            expected_target=target["name"],
        )
    built = await read()
    check(
        len(built) == len(original) + 4 and built[:-4] == original,
        "existing graph changed",
    )
    for i, node in enumerate(built[-4:]):
        edges = node["edges"]
        check(node == added[i] | {"edges": edges}, "activity changed")
        if i == 3:
            check(not edges, "Sink has outputs")
            continue
        target = added[i + 1]["id"]
        expected = {"kind": "port", "port": 1} if spaced else {"kind": "next"}
        check(edges == [expected | {"target": target}], "wrong connection")
    return built


def structure(nodes):
    return [
        {k: v for k, v in row.items() if k not in ("token_count", "tokens_in")}
        for row in nodes
    ]


async def phase(model, args, saved=None):
    flow = args.flow
    codex = args.check_codex and saved is None
    with (
        owned_model(model) as (state, child),
        model.with_suffix(".jsonl").open("x", encoding="utf8") as log,
    ):
        async with asyncio.timeout(240), transport(codex) as request:
            instance = state["instance_id"]
            generation = state["status"]["generation"]

            async def call(op, **kwargs):
                check(child.poll() is None and alive(state), "child exited")
                data = await request(op, kwargs)
                print(json.dumps([op, data], ensure_ascii=False), file=log, flush=True)
                if op == "save_model_as_copy":
                    check(Path(data["source"]) == model, "wrong saved source")
                    return data
                check(data["model_id"] == f"{instance}:{generation}", "wrong model")
                if op in (CREATE, CONNECT):
                    check(
                        data["verified"] and Path(data["history"]).is_file(),
                        "unverified edit",
                    )
                else:
                    check(
                        Path(data["path"]).resolve(strict=True) == model, "wrong file"
                    )
                return data

            async def read():
                return await pages(call, "get_process_flow", "nodes", name=flow)

            async def other_flows():
                catalog = await pages(call, "list_process_flows", "flows")
                return {
                    entry["name"]: structure(
                        await pages(
                            call, "get_process_flow", "nodes", name=entry["name"]
                        )
                    )
                    for entry in catalog
                    if entry["name"] != flow
                }

            bound = await call("connect", instance_id=instance)
            check(
                bound["pid"] == child.pid
                and bound["bridge_version"] >= 6
                and not bound["running"]
                and bound["time"] == 0,
                "invalid session",
            )
            await call("get_model_info")
            await call("get_connections", limit=1)
            if saved is None:
                others = await other_flows()
                built = await build(call, flow, read, args.spaced)
                check(await other_flows() == others, "another flow changed")
                backup = await call(
                    "save_model_as_copy", confirm_change_active_path=True
                )
                file = Path(backup["file"]).resolve(strict=True)
                check(
                    file.parent == (RUNTIME / instance).resolve()
                    and file.suffix == ".fsm",
                    "wrong backup location",
                )
                copy = model.parent / "Reopened.fsm"
                shutil.copyfile(file, copy)
                check(digest(copy) == backup["sha256"], "backup mismatch")
                return copy, (structure(built), others)

            saved, others = saved
            check(structure(await read()) == saved, "save/reopen changed graph")
            check(await other_flows() == others, "reopen changed another flow")
            await call("reset")
            check(structure(await read()) == saved, "reset changed graph")
            check(await other_flows() == others, "reset changed another flow")
            counts = {}
            for t, expected in ((1, [1, 0]), (3, [0, 1]), (5, [0, 0])):
                await call("run_until", time=t, speed=1000)
                done = await call("wait_until_finished", timeout=45)
                check(not done["running"] and done["time"] == t, "wrong stop time")
                nodes = await read()
                check(structure(nodes[-4:]) == saved[-4:], "chain changed")
                counts[t] = [node["token_count"] for node in nodes[-3:-1]]
                check(
                    counts[t] == [n * args.instances for n in expected],
                    f"wrong Delay token counts at {t}",
                )
            check(nodes[-1]["tokens_in"] == args.instances, "unexpected Sink arrivals")
            return counts, nodes[-1]["tokens_in"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Trusted, dedicated .fsm fixture")
    parser.add_argument("--flow", required=True, help="Existing Process Flow name")
    parser.add_argument("--check-codex", action="store_true")
    parser.add_argument(
        "--spaced",
        action="store_true",
        help="Require port edges at spacing 100 instead of next edges at spacing 20",
    )
    parser.add_argument(
        "--instances", type=int, default=1, help="Expected active instances after reset"
    )
    args = parser.parse_args()
    if args.instances < 1:
        parser.error("--instances must be positive")
    folder = ROOT / "logs" / ("flow_build_" + uuid4().hex)
    check(folder.resolve() == folder, "redirected test directory")
    private_folder(folder)
    try:
        source = args.model.resolve(strict=True)
        check(source.is_file() and source.suffix.lower() == ".fsm", "invalid fixture")
        original = digest(source)
        model = folder / "Fixture.fsm"
        try:
            shutil.copyfile(source, model)
            check(
                not source.samefile(model) and digest(model) == original, "invalid copy"
            )
            copy, graph = asyncio.run(phase(model, args))
            counts, received = asyncio.run(phase(copy, args, graph))
        finally:
            check(digest(source) == original, "source file changed")
        check(digest(model) == original, "fixture overwritten")
    except Exception:  # noqa: BLE001 - retain private diagnostics locally
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf8")
        print(json.dumps({"ok": False, "run": folder.name}))
        return 1
    print(
        json.dumps(
            {
                "ok": True,
                "run": folder.name,
                "codex": args.check_codex,
                "hashes_match": True,
                "reopened": True,
                "delay_tokens": counts,
                "spaced": args.spaced,
                "sink_tokens_in": received,
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
