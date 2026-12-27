"""Exercise Process Flow graph edits, persistence and routing on a private copy."""

import argparse
import asyncio
import json
import shutil
import sys
import traceback
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow_build import CONNECT, CREATE, owned_model, structure, transport
from inspection import ROOT, check, digest, pages

from flexsim_mcp.config import RUNTIME
from flexsim_mcp.protocol import alive, private_folder

NEW = "create_process_flow"
DROP = "delete_process_flow"
DELETE = "delete_process_flow_activity"
DISCONNECT = "disconnect_process_flow_activities"
RECONNECT = "reconnect_process_flow_activities"
RENAME = "rename_process_flow_node"
EDITS = {NEW, DROP, DELETE, DISCONNECT, RECONNECT, CONNECT, CREATE, RENAME}
SCRIPT_OPS = {"get_script", "preview_script", "set_script"}


async def read(call, name):
    return await pages(call, "get_process_flow", "nodes", name=name)


async def graphs(call):
    catalog = await pages(call, "list_process_flows", "flows")
    result = {}
    for entry in catalog:
        name = entry["name"]
        check(name not in result, "ambiguous graph name")
        result[name] = structure(await read(call, name))
        check(len(result[name]) == entry["node_count"], "node count changed")
    return result


async def reject(call, code, op, **kwargs):
    """Both transports raise RuntimeError containing the MCP rejection code."""
    try:
        await call(op, **kwargs)
    except RuntimeError as exc:
        if f"'code': '{code}'" not in str(exc) and not str(exc).endswith(f" {code}。"):
            raise
        return
    raise RuntimeError(f"{op} unexpectedly accepted, expected {code}")


async def branch(call, name, port, *, dynamic=False):
    await call(NEW, name=name)
    empty = await read(call, name)
    check(all(n["type"] == "DisplayBlock" for n in empty), "unexpected initial nodes")
    routing = {"decision_port": port}
    if dynamic:
        routing["decision_time"] = 4
    specs = [
        (
            "Input",
            "InterArrivalSource",
            300,
            50,
            {"inter_arrival_time": 3 if dynamic else 10},
        ),
        ("Lead", "Delay", 300, 70, {"delay": 1}),
        ("Gate", "Decide", 300, 150, routing),
        ("Left", "Delay", 100, 250, {"delay": 2 if dynamic else 3}),
        ("Right", "Delay", 500, 250, {"delay": 2 if dynamic else 3}),
        ("Output", "Sink", 300, 350, {}),
    ]
    if port == 1:
        # Removing this node later must renumber every real activity and edge.
        specs.insert(0, ("Temporary", "Delay", 700, 100, {"delay": 6}))
    for label, kind, x, y, params in specs:
        await call(
            CREATE,
            name=name,
            activity_name=label,
            activity_type=kind,
            x=x,
            y=y,
            **params,
        )
    nodes = await read(call, name)
    initial = {n["name"]: n for n in nodes[len(empty) :]}
    check(len(initial) == len(specs), "unexpected activity count")
    for label, kind, x, y, params in specs:
        node = initial[label]
        check(
            node["type"] == kind
            and not node["edges"]
            and (node["x"], node["y"]) == (x, y)
            and all(node[k] == v for k, v in params.items()),
            f"wrong activity settings for {label}",
        )
    ids = {label: node["id"] for label, node in initial.items()}

    def link(source, target, new=None):
        args = {
            "name": name,
            "source_id": ids[source],
            "target_id": ids[target],
            "expected_source": source,
            "expected_target": target,
        }
        if new:
            args.update(new_target_id=ids[new], expected_new_target=new)
        return args

    async def edit(op, source, target, new=None, *, expected):
        await call(op, **link(source, target, new))
        current = (await read(call, name))[ids[source] - 1]
        edges = []
        for i, dest in enumerate(expected, 1):
            edge = (
                {"kind": "next"}
                if (source, dest) == ("Input", "Lead")
                else {"kind": "port", "port": i}
            )
            edges.append(edge | {"target": ids[dest]})
        check(
            current["name"] == source and current["edges"] == edges,
            f"{op} changed edge order at {source}",
        )

    await edit(CONNECT, "Input", "Lead", expected=["Lead"])
    if port == 1:
        await edit(DISCONNECT, "Input", "Lead", expected=[])
        await edit(CONNECT, "Input", "Lead", expected=["Lead"])
        await edit(RECONNECT, "Input", "Lead", "Temporary", expected=["Temporary"])
        await edit(RECONNECT, "Input", "Temporary", "Lead", expected=["Lead"])
    await edit(CONNECT, "Lead", "Gate", expected=["Gate"])
    if port == 1:
        await edit(CONNECT, "Gate", "Temporary", expected=["Temporary"])
        await edit(CONNECT, "Gate", "Left", expected=["Temporary", "Left"])
        await edit(DISCONNECT, "Gate", "Temporary", expected=["Left"])
        await edit(CONNECT, "Gate", "Temporary", expected=["Left", "Temporary"])
        await edit(RECONNECT, "Gate", "Temporary", "Right", expected=["Left", "Right"])
        # Replacing port 1 must not promote the other arm as a disconnect would.
        await edit(
            RECONNECT, "Gate", "Left", "Temporary", expected=["Temporary", "Right"]
        )
        await edit(RECONNECT, "Gate", "Temporary", "Left", expected=["Left", "Right"])
    else:
        await edit(CONNECT, "Gate", "Left", expected=["Left"])
        await edit(CONNECT, "Gate", "Right", expected=["Left", "Right"])
    for arm in ("Left", "Right"):
        await edit(CONNECT, arm, "Output", expected=["Output"])
    if port == 1:
        before = await read(call, name)
        await reject(call, "flow_not_empty", DROP, name=name, confirm=True)
        await reject(
            call,
            "connected_activity",
            DELETE,
            name=name,
            node_id=ids["Gate"],
            expected_name="Gate",
            confirm=True,
        )
        await reject(call, "already_connected", CONNECT, **link("Input", "Lead"))
        await reject(call, "flow_cycle", RECONNECT, **link("Left", "Output", "Gate"))
        check(await read(call, name) == before, "rejected edit changed graph")
        await call(
            DELETE,
            name=name,
            node_id=ids["Temporary"],
            expected_name="Temporary",
            confirm=True,
        )

    final = await read(call, name)
    check(
        final[: len(empty)] == empty and len(final) == len(empty) + 6,
        "wrong graph size",
    )
    source, lead, gate, left, right, sink = range(len(empty) + 1, len(empty) + 7)
    expected = {
        "Input": [{"kind": "next", "target": lead}],
        "Lead": [{"kind": "port", "port": 1, "target": gate}],
        "Gate": [
            {"kind": "port", "port": 1, "target": left},
            {"kind": "port", "port": 2, "target": right},
        ],
        "Left": [{"kind": "port", "port": 1, "target": sink}],
        "Right": [{"kind": "port", "port": 1, "target": sink}],
        "Output": [],
    }
    for rank, (label, edges) in enumerate(expected.items(), source):
        check(
            final[rank - 1] == initial[label] | {"id": rank, "edges": edges},
            f"unexpected node after renumbering: {label}",
        )
    return structure(final)


async def build(call):
    original = await graphs(call)
    prefix = "TestGraph_" + uuid4().hex[:10]
    await call(NEW, name=prefix)
    await call(DROP, name=prefix, confirm=True)
    check(await graphs(call) == original, "empty graph deletion changed catalog")
    names = [prefix + suffix for suffix in ("_A", "_B", "_Timed")]
    saved = original.copy()
    for name, port in zip(names, (1, 2, 2), strict=True):
        saved[name] = await branch(call, name, port, dynamic=name == names[-1])
        check(await graphs(call) == saved, "unexpected changes to other graphs")
    return saved, names


async def simulate(call, saved, names):
    check(await graphs(call) == saved, "save/reopen changed graph")
    await call("reset")
    check(await graphs(call) == saved, "reset changed graph")
    # The timed graph reaches Decide at 1 and 4. Equality at 4 must switch
    # from the configured port 2 to port 1. The third token reaches it at 7.
    expected = {
        2: [[1, 0, 0], [0, 1, 0], [0, 1, 0]],
        5: [[0, 0, 1], [0, 0, 1], [1, 0, 1]],
        6.5: [[0, 0, 1], [0, 0, 1], [0, 0, 2]],
    }
    counts = {}
    for t, routes in expected.items():
        await call("run_until", time=t, speed=1000)
        done = await call("wait_until_finished", timeout=45)
        check(not done["running"] and done["time"] == t, "unexpected stop time")
        counts[t] = []
        for name, route in zip(names, routes, strict=True):
            nodes = await read(call, name)
            check(structure(nodes) == saved[name], "graph changed while running")
            left, right, sink = nodes[-3:]
            observed = [left["token_count"], right["token_count"], sink["tokens_in"]]
            check(
                observed == route, f"wrong token routing in {name} at {t}: {observed}"
            )
            counts[t].append(observed)
    await reject(call, "reset_required", NEW, name=names[0] + "_late")
    check(await graphs(call) == saved, "unexpected graph after simulation")
    return counts


async def phase(model, codex=False, saved=None, *, prepare=build, observe=simulate):
    with (
        owned_model(model) as (state, child),
        model.with_suffix(".jsonl").open("x", encoding="utf8") as log,
    ):
        instance = state["instance_id"]
        generation = state["status"]["generation"]
        runtime = (RUNTIME / instance).resolve(strict=True)
        async with asyncio.timeout(240), transport(codex) as request:

            async def call(op, **params):
                check(child.poll() is None and alive(state), "child exited")
                try:
                    data = await request(op, params)
                except RuntimeError as exc:
                    print(json.dumps([op, str(exc)]), file=log, flush=True)
                    raise
                # Omit model code, diffs and one-time previews from the transcript.
                record = {"session": instance} if op in SCRIPT_OPS else data
                print(
                    json.dumps([op, record], ensure_ascii=False), file=log, flush=True
                )
                if op == "save_model_as_copy":
                    check(Path(data["source"]) == model, "wrong saved source")
                    return data
                if op == "get_capabilities":
                    check(
                        data["bridge_version"] == 11
                        and data["server_build"] == "0.4.0"
                        and data["flow_assign_labels"]
                        and data["flow_label_decision"]
                        and EDITS <= set(data["resource_edits"]),
                        "stale capabilities",
                    )
                    return data
                check(data["model_id"] == f"{instance}:{generation}", "wrong model")
                if op in EDITS or op == "set_script":
                    history = Path(data["history"]).resolve(strict=True)
                    check(
                        data["verified"] and history.parent == runtime / "history",
                        "missing verification or history",
                    )
                elif op not in SCRIPT_OPS:
                    check(
                        Path(data["path"]).resolve(strict=True) == model, "wrong copy"
                    )
                return data

            sessions = await request("list_instances", {})
            check(
                any(
                    row.get("instance_id") == instance
                    and row["pid"] == child.pid
                    and Path(row["path"]).resolve() == model
                    for row in sessions["instances"]
                ),
                "private test process not found",
            )
            bound = await call("connect", instance_id=instance)
            check(
                bound["pid"] == child.pid
                and bound["bridge_version"] == 11
                and not bound["running"]
                and bound["time"] == 0,
                "invalid session",
            )
            await call("ping")
            await call("get_capabilities")
            await call("get_status")
            await call("get_model_info")
            await call("list_objects", limit=1)
            await call("get_connections", limit=1)
            if saved is not None:
                return await observe(call, *saved)
            result = await prepare(call)
            backup = await call("save_model_as_copy", confirm_change_active_path=True)
            file = Path(backup["file"]).resolve(strict=True)
            check(file.parent == runtime and file.suffix == ".fsm", "wrong backup")
            copy = model.parent / "Reopened.fsm"
            with file.open("rb") as src, copy.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            check(digest(copy) == backup["sha256"], "backup mismatch")
            return copy, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Trusted .fsm fixture to copy")
    parser.add_argument("--check-codex", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "logs" / ("flow_graph_" + uuid4().hex)
    check(folder.resolve() == folder, "redirected test directory")
    private_folder(folder)
    try:
        source = args.model.resolve(strict=True)
        check(source.is_file() and source.suffix.lower() == ".fsm", "invalid fixture")
        original = digest(source)
        model = folder / "Fixture.fsm"
        with source.open("rb") as src, model.open("xb") as dst:
            shutil.copyfileobj(src, dst)
        check(not source.samefile(model) and digest(model) == original, "invalid copy")
        try:
            copy, saved = asyncio.run(phase(model, codex=args.check_codex))
            before = digest(copy)
            counts = asyncio.run(phase(copy, saved=saved))
            check(digest(copy) == before, "reopened file changed")
        finally:
            hashes = {
                "expected": original,
                "source": digest(source),
                "copy": digest(model),
            }
            (folder / "hashes.json").write_text(json.dumps(hashes), encoding="utf8")
            check(len(set(hashes.values())) == 1, "source or fixture overwritten")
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
                "original_flows": len(saved[0]) - len(saved[1]),
                "left_right_sink": counts,
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
