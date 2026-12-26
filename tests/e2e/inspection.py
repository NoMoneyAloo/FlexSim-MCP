"""Inspect a trusted .fsm through real stdio, optionally checking installed Codex.

Only a private, fresh copy is opened. By default no simulation controls are sent.
--exercise-model explicitly allows reset and a short run on that same copy.
"""

import argparse
import asyncio
import hashlib
import json
import shutil
import subprocess
import sys
import traceback
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from check_codex import AppServer, codex_exe

from flexsim_mcp import launcher
from flexsim_mcp.protocol import alive, private_folder

INSPECTION = {
    "flexsim_" + name
    for name in (
        "list_model_parameters",
        "get_model_parameter",
        "list_groups",
        "get_group",
        "list_lists",
        "get_list",
        "list_process_flows",
        "get_process_flow",
    )
}


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


async def pages(call, operation, key, **args):
    """Force a page boundary even for small catalogs and check every cursor."""
    rows = []
    total = None
    while True:
        offset = len(rows)
        limit = 50 if offset else 1
        page = await call(operation, offset=offset, limit=limit, **args)
        if total is None:
            total = page["total"]
        batch = page[key]
        check(isinstance(batch, list) and len(batch) <= limit, "invalid page")
        rows.extend(batch)
        check(page["total"] == total and len(rows) <= total, "total changed")
        if page["next_offset"] is None:
            check(len(rows) == total, "incomplete result")
            return rows
        check(batch and page["next_offset"] == len(rows) < total, "bad cursor")


async def snapshot(call):
    parameters = await pages(call, "list_model_parameters", "parameters")
    groups = await pages(call, "list_groups", "groups")
    lists = await pages(call, "list_lists", "lists")
    flows = await pages(call, "list_process_flows", "flows")
    for rows in (parameters, groups, lists, flows):
        keys = {(r.get("table"), r["name"]) for r in rows}
        check(len(keys) == len(rows), "ambiguous or duplicate page results")
    for row in parameters:
        result = await call("get_model_parameter", name=row["name"], table=row["table"])
        parameter = result["parameter"]
        # Dynamic values are deliberately omitted by the read-only bridge.
        check(parameter == row, "parameter mismatch")

    totals = {
        "parameters": len(parameters),
        "groups": len(groups),
        "lists": len(lists),
        "flows": len(flows),
        "members": 0,
        "entries": 0,
        "content": 0,
        "backorders": 0,
        "nodes": 0,
        "edges": 0,
    }
    for row in groups:
        members = await pages(call, "get_group", "members", name=row["name"])
        check(len(members) == row["count"], "group size mismatch")
        check(all("name" in m for m in members), "member without a name")
        totals["members"] += len(members)
    for row in lists:
        entries = await pages(call, "get_list", "entries", name=row["name"])
        # get_list may expose just one partition. Content covers all partitions.
        check(len(entries) <= row["content"], "entries exceed global content")
        totals["entries"] += len(entries)
        totals["content"] += row["content"]
        totals["backorders"] += row["backorders"]
    for row in flows:
        nodes = await pages(call, "get_process_flow", "nodes", name=row["name"])
        check(len(nodes) == row["node_count"], "flow size mismatch")
        ids = {n["id"] for n in nodes}
        check(ids == set(range(1, len(nodes) + 1)), "incomplete or duplicate node IDs")
        for node in nodes:
            check({"name", "type", "edges"} <= node.keys(), "missing node fields")
            for edge in node["edges"]:
                check({"target", "kind"} <= edge.keys(), "missing edge fields")
                check(edge["target"] in ids or edge["target"] is None, "unknown node")
                check(edge["kind"] in ("next", "port"), "unexpected edge kind")
            totals["edges"] += len(node["edges"])
        totals["nodes"] += len(nodes)
    return totals


class Inspection:
    def __init__(self, child, state, copy, stream, partitions):
        self.partitions = partitions
        self.child = child
        self.state = state
        self.copy = copy
        self.stream = stream
        self.verify(state["status"])

    def verify(self, data):
        check(self.child.poll() is None and alive(self.state), "process changed")
        check(self.child.pid == self.state["pid"], "unexpected process")
        check(data["session"] == self.state["instance_id"], "instance changed")
        check(
            data["generation"] == self.state["status"]["generation"], "model switched"
        )
        check(Path(data["path"]).resolve(strict=True) == self.copy, "wrong model")
        check(data["bridge_version"] == 4, "expected Bridge 4")

    async def bind(self, call):
        instance = self.state["instance_id"]
        bound = await call("connect", instance_id=instance)
        self.verify(bound)
        check(
            bound["instance_id"] == instance and bound["pid"] == self.child.pid,
            "unexpected binding",
        )
        capabilities = await call("get_capabilities")
        check(capabilities["server_build"] == "0.3.0", "unexpected MCP version")
        check(
            capabilities["bridge_version"] == 4 and capabilities["model_inspection"],
            "unexpected capabilities",
        )
        return await self.stopped(call)

    async def stopped(self, call):
        data = await call("get_status")
        self.verify(data)
        check(not data["running"], "expected stopped model")
        return data["time"]

    async def inspect(self, call):
        before = await self.bind(call)
        self.verify(await call("get_model_info"))
        self.verify(await call("get_connections", limit=1))
        fingerprint = hashlib.sha256()

        async def read(op, **params):
            data = await call(op, **params)
            self.verify(data)
            check(data["time"] == before and not data["running"], "model advanced")
            stable = {k: v for k, v in data.items() if k != "id"}
            fingerprint.update(
                json.dumps([op, params, stable], sort_keys=True).encode()
            )
            return data

        counts = await snapshot(read)
        if self.partitions and before:
            list_name, group_name = self.partitions
            members = await pages(read, "get_group", "members", name=group_name)
            total = 0
            for member in members:
                entries = await pages(
                    read,
                    "get_list",
                    "entries",
                    name=list_name,
                    partition_object=member["name"],
                )
                total += len(entries)
            summary = await read("get_list", name=list_name, limit=1)
            check(
                total > 0 and total == summary["list"]["content"],
                "partition count mismatch",
            )
            counts["object_entries"] = total
        check(await self.stopped(call) == before, "model time changed during read")
        return {"time": before, "snapshot": fingerprint.hexdigest(), **counts}

    async def exercise(self, call):
        check(await self.bind(call) == 0, "exercise requires time zero")
        self.verify(await call("reset"))
        check(await self.stopped(call) == 0, "reset failed")
        try:
            self.verify(await call("run_until", time=5, speed=1000))
            self.verify(
                await call("wait_until_finished", timeout=45, return_on_empty=True)
            )
        finally:
            state = await call("get_status")
            self.verify(state)
            if state["running"]:
                self.verify(await call("stop"))
        check(await self.stopped(call) == 5, "target time not reached")

    def log(self, client, op, body):
        print(
            json.dumps([client, op, body], ensure_ascii=False),
            file=self.stream,
            flush=True,
        )

    async def codex(self, catalog, expected):
        proc = await asyncio.create_subprocess_exec(
            codex_exe(),
            "app-server",
            "--stdio",
            cwd=ROOT,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            limit=16 * 1024 * 1024,
        )
        try:
            app = AppServer(proc)
            await app.request(
                "initialize",
                {
                    "clientInfo": {"name": "flexsim_inspection", "version": "0.3.0"},
                    "capabilities": {
                        "experimentalApi": True,
                        "explicitGatewayOauth": True,
                    },
                },
            )
            await app.send({"method": "initialized"})
            thread = await app.request(
                "thread/start",
                {"cwd": str(ROOT), "ephemeral": True, "sandbox": "read-only"},
            )
            thread_id = thread["thread"]["id"]
            tools = await app.catalog(thread_id)
            check(set(tools) == catalog, "Codex catalog differs from stdio")

            async def call(op, **kwargs):
                data = await app.read(thread_id, "flexsim_" + op, kwargs)
                self.log("codex", op, data)
                return data

            check(
                await self.inspect(call) == expected,
                "Codex snapshot differs from stdio",
            )
        finally:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.communicate(), timeout=5)
            except TimeoutError:
                if proc.returncode is None:
                    proc.kill()
                await proc.wait()

    async def run(self, args, original_hash):
        params = StdioServerParameters(
            command=sys.executable,
            args=["-I", "-B", "-X", "utf8", str(ROOT / "run.py")],
            cwd=ROOT,
        )
        async with stdio_client(params) as (r, w), ClientSession(r, w) as client:
            await client.initialize()
            tools = {t.name: t for t in (await client.list_tools()).tools}
            check(INSPECTION <= tools.keys(), "missing inspection tools")
            check(
                all(tools[k].annotations.readOnlyHint for k in INSPECTION),
                "inspection annotation mismatch",
            )

            async def call(op, *, missing=False, **kwargs):
                reply = await client.call_tool("flexsim_" + op, kwargs)
                body = reply.structuredContent
                self.log("stdio", op, body)
                check(body and not reply.isError, "unexpected MCP response")
                if missing:
                    check(
                        body["ok"] is False and body["error"]["code"] == "not_found",
                        "missing name not rejected",
                    )
                    return None
                check(body["ok"] is True, f"failed tool: {op}")
                return body["data"]

            totals = await self.inspect(call)
            absent = "Absent_" + uuid4().hex
            for op in ("get_group", "get_list", "get_process_flow"):
                await call(op, missing=True, name=absent)
            params_page = await call("list_model_parameters", offset=0, limit=1)
            table = (
                params_page["parameters"][0]["table"]
                if totals["parameters"]
                else absent
            )
            await call("get_model_parameter", missing=True, name=absent, table=table)
            check(await self.stopped(call) == totals["time"], "unexpected state change")
            report = {"tools": len(tools), "stdio": totals, "codex": args.check_codex}
            if args.check_codex:
                await self.codex(set(tools), totals)
            if args.exercise_model:
                check(
                    digest(self.copy) == original_hash, "copy changed before exercise"
                )
                await self.exercise(call)
                final = await self.inspect(call)
                check(final["content"] > 0, "exercise did not populate global lists")
                report["exercised"] = final
                if args.check_codex:
                    await self.codex(set(tools), final)
            return report


async def probe(test, args, original_hash):
    async with asyncio.timeout(300):
        return await test.run(args, original_hash)


def inspect_copy(args, folder):
    source = args.model.resolve(strict=True)
    check(source.is_file() and source.suffix.lower() == ".fsm", "trusted .fsm required")
    copy = folder / "MCP_Inspection.fsm"
    before = digest(source)
    with source.open("rb") as src, copy.open("xb") as dest:
        shutil.copyfileobj(src, dest)
    check(not copy.samefile(source) and digest(copy) == before, "invalid copy")
    children = []
    spawn = subprocess.Popen

    def track(command, **kw):
        check(
            not children
            and Path(command[1]) == copy
            and "nogui_disablemsg_runscript" in command,
            "unexpected launch",
        )
        child = spawn(command, **kw)
        children.append(child)
        return child

    try:
        with patch.object(launcher.subprocess, "Popen", track):
            state = launcher.start(copy, headless=True)
        check(len(children) == 1, "unexpected process count")
        with (folder / "responses.jsonl").open("x", encoding="utf-8") as stream:
            test = Inspection(children[0], state, copy, stream, args.partitions)
            return asyncio.run(probe(test, args, before))
    finally:
        try:
            for child in children:
                if child.poll() is None:
                    child.terminate()
                    child.wait(10)
        finally:
            after = {"expected": before, "source": digest(source), "copy": digest(copy)}
            (folder / "hashes.json").write_text(json.dumps(after), encoding="utf-8")
            check(len(set(after.values())) == 1, "model file changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Trusted input .fsm to copy")
    parser.add_argument("--check-codex", action="store_true")
    parser.add_argument(
        "--exercise-model",
        action="store_true",
        help="Run the copy to t=5, requiring nonempty global lists",
    )
    parser.add_argument(
        "--partitions",
        nargs=2,
        metavar=("LIST", "GROUP"),
        help="Check all contents of a List partitioned by Group members at nonzero time",
    )
    args = parser.parse_args()
    folder = ROOT / "logs" / ("inspection_" + uuid4().hex)
    check(folder.resolve() == folder, "redirected log directory")
    private_folder(folder)
    try:
        report = inspect_copy(args, folder)
    except Exception:  # noqa: BLE001 - keep diagnostics inside the private test directory
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        print(json.dumps({"ok": False, "run": folder.name}))
        return 1
    print(json.dumps({"ok": True, "run": folder.name, "hashes_match": True, **report}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
