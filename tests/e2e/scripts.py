"""Exercise reviewed FlexScript editing on an isolated copy of a trusted model."""

import argparse
import asyncio
import hashlib
import json
import shutil
import sys
import traceback
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow_build import CONNECT, CREATE, owned_model, transport
from flow_graph import DELETE, NEW, graphs, read, reject
from inspection import ROOT, check, digest, pages

from flexsim_mcp.config import RUNTIME
from flexsim_mcp.protocol import alive, private_folder

GET = "get_script"
PREVIEW = "preview_script"
SET = "set_script"
RESTORE = "restore_script"


def target(flow, node, field):
    return {
        "name": flow,
        "node_id": node["id"],
        "expected_name": node["name"],
        "property_name": field,
    }


def snapshot(row):
    return row["kind"], row["source"], row.get("value"), row["toggled"]


async def inventory(call, name, scope):
    fields = await pages(call, "list_scripts", "scripts", name=name, scope=scope)
    return [row["property_name"] for row in fields]


async def existing_code(call, original):
    """Do not write to existing activities or print their scripts."""
    fingerprints = []
    for flow, nodes in original.items():
        custom = [node for node in nodes if node["type"] == "CustomCode"]
        if not custom:
            continue
        fields = await inventory(call, flow, "flow")
        check(fields.count("Code") == len(custom), "incomplete CustomCode inventory")
        for node in custom:
            result = await call(GET, **target(flow, node, "Code"))
            check(result["kind"] == "script" and result["source"], "unreadable code")
            fingerprints.append(hashlib.sha256(result["source"].encode()).hexdigest())
    return fingerprints


async def write(call, location, source):
    previous = snapshot(await call(GET, **location))
    pending = await call(PREVIEW, **location, source=source)
    check(pending["valid"] and pending["preview_id"], "preview rejected valid code")
    check(
        pending["executed"] is False
        and pending["source_sha256"] == hashlib.sha256(source.encode()).hexdigest()
        and pending["original_kind"] == previous[0]
        and pending["diff"],
        "preview does not identify the intended change",
    )
    check(snapshot(await call(GET, **location)) == previous, "preview changed field")
    result = await call(SET, preview_id=pending["preview_id"], confirm=True)
    actual = await call(GET, **location)
    check(actual["kind"] == "script" and actual["source"] == source, "wrong code")
    return result["history_id"], pending["preview_id"]


async def exercise_guardrails(call, location):
    previous = snapshot(await call(GET, **location))
    check(previous[0] == "number" and previous[2] == 2, "expected numeric Delay")
    failed = await call(PREVIEW, **location, source="return (2 + );")
    check(
        failed["valid"] is False
        and failed["executed"] is False
        and failed["diagnostic"]
        and not failed.get("preview_id"),
        "bad code passed",
    )
    check(snapshot(await call(GET, **location)) == previous, "bad code changed Delay")
    history, ticket = await write(call, location, "return 7;")
    await reject(call, "invalid_preview", SET, preview_id=ticket, confirm=True)
    check(
        (await call(GET, **location))["source"] == "return 7;", "replay changed Delay"
    )
    await call(RESTORE, history_id=history, confirm=True)
    check(snapshot(await call(GET, **location)) == previous, "numeric restore failed")


async def check_blank_activity(call, name):
    """An unconnected CustomCode with content must survive a deletion attempt."""
    label = "BlankCheck"
    await call(
        CREATE, name=name, activity_name=label, activity_type="CustomCode", x=500, y=150
    )
    node = next(row for row in await read(call, name) if row["name"] == label)
    location = target(name, node, "Code")
    blank = snapshot(await call(GET, **location))
    check(blank[1] == "", "expected empty script")
    history, _ = await write(call, location, "// 不能直接刪除\nint x=2;")
    args = {
        "name": name,
        "node_id": node["id"],
        "expected_name": label,
        "confirm": True,
    }
    await reject(call, "script_not_empty", DELETE, **args)
    await call(RESTORE, history_id=history, confirm=True)
    check(snapshot(await call(GET, **location)) == blank, "empty script restore failed")
    await call(DELETE, **args)
    check(
        all(n["name"] != label for n in await read(call, name)),
        "empty activity remains",
    )


OBJECT_FIELDS = {
    "Source": "OnReset OnMessage OnCreation OnExit InterArrivalTime SendToPort",
    "Queue": "OnReset OnMessage OnEntry OnExit SendToPort",
    "Processor": "OnReset OnMessage OnEntry OnExit OnProcessFinish OnSetupFinish ProcessTime SetupTime SendToPort",
    "Sink": "OnReset OnMessage OnEntry",
}


async def check_object_fields(call, name, kind):
    fields = await inventory(call, name, "object")
    for key in OBJECT_FIELDS[kind].split():
        check(key in fields, f"missing {kind}.{key}")
        loc = {"name": name, "property_name": key}
        before = snapshot(await call(GET, **loc))
        if key.startswith("On"):
            check(before == ("missing", None, None, 0), f"expected unset {kind}.{key}")
        source = (
            "// 中文\nint testNumber=7;"
            if key.startswith("On")
            else "// 新設定\nreturn 1;"
        )
        history, _ = await write(call, loc, source)
        await call(RESTORE, history_id=history, confirm=True)
        check(
            snapshot(await call(GET, **loc)) == before,
            f"failed to restore {kind}.{key}",
        )


async def build_flow(call, name):
    await call(NEW, name=name)
    await check_blank_activity(call, name)
    specs = [
        ("Input", "InterArrivalSource", 300, 50, {"inter_arrival_time": 10}),
        ("Label", "CustomCode", 300, 150, {}),
        ("Wait", "Delay", 300, 250, {"delay": 2}),
        ("Route", "Decide", 300, 350, {"decision_port": 1}),
        ("Left", "Sink", 100, 450, {}),
        ("Right", "Sink", 500, 450, {}),
    ]
    for label, kind, x, y, options in specs:
        await call(
            CREATE,
            name=name,
            activity_name=label,
            activity_type=kind,
            x=x,
            y=y,
            **options,
        )
    nodes = {row["name"]: row for row in await read(call, name)}
    fields = set(await inventory(call, name, "flow"))
    check({"Code", "Decision", "DelayTime"} <= fields, "missing flow fields")
    code = target(name, nodes["Label"], "Code")
    wait = target(name, nodes["Wait"], "DelayTime")
    gate = target(name, nodes["Route"], "Decision")
    await exercise_guardrails(call, wait)
    scripts = [
        (
            code,
            '// 設定揀貨路線，經第二出口離開\nToken token=param(3);\ntoken.labels.assert("Lane").value=2;',
        ),
        (wait, "return 1 + 1;"),
        (gate, 'Token token=param(3);\nreturn token.labels["Lane"].value;'),
    ]
    for location, source in scripts:
        await write(call, location, source)
    for start, end in [
        ("Input", "Label"),
        ("Label", "Wait"),
        ("Wait", "Route"),
        ("Route", "Left"),
        ("Route", "Right"),
    ]:
        await call(
            CONNECT,
            name=name,
            source_id=nodes[start]["id"],
            target_id=nodes[end]["id"],
            expected_source=start,
            expected_target=end,
        )
    return scripts


async def build_line(call, prefix):
    kinds = ["Source", "Queue", "Processor", "Sink"]
    names = [prefix + kind for kind in kinds]
    source, _, processor, sink = names
    for i, (name, kind) in enumerate(zip(names, kinds, strict=True)):
        row = await call(
            "create_object", object_type=kind, name=name, x=100 + 5 * i, y=100
        )
        check(row["name"] == name and row["type"] == kind, "unexpected object")
        await check_object_fields(call, name, kind)
    links = await call("connect_sequence", names=names)
    check(len(links["connections"]) == 3, "missing 3D ports")
    await call(
        "set_arrival_schedule",
        name=source,
        rows=[{"time": 0, "product": "Trial", "quantity": 1}],
    )
    await call("set_property", name=processor, property_name="SetupTime", value=0)
    # Creating other objects and links must not leave stale event references.
    for name, kind in zip(names, kinds, strict=True):
        catalog = await pages(
            call, "list_scripts", "scripts", name=name, scope="object"
        )
        missing = {
            row["property_name"]
            for row in catalog
            if row["trigger"] and row["kind"] == "missing"
        }
        expected = {
            field for field in OBJECT_FIELDS[kind].split() if field.startswith("On")
        }
        check(expected <= missing, f"stale event bindings on {kind}")
    scripts = []
    for name, field, source_text in [
        (processor, "ProcessTime", "return 2;"),
        (
            source,
            "OnCreation",
            'Object station=ownerobject(c);\nstation.labels.assert("Created").value=1;',
        ),
        (
            sink,
            "OnEntry",
            'Object station=ownerobject(c);\nstation.labels.assert("ReceivedAt").value=Model.time;',
        ),
    ]:
        check(
            field in await inventory(call, name, "object"), f"missing 3D field {field}"
        )
        location = {"name": name, "property_name": field}
        if field == "OnCreation":
            initial = snapshot(await call(GET, **location))
            check(initial == ("missing", None, None, 0), "expected unset trigger")
            history, _ = await write(call, location, source_text)
            await call(RESTORE, history_id=history, confirm=True)
            check(
                snapshot(await call(GET, **location)) == initial,
                "unset trigger was not restored",
            )
            check(
                field in await inventory(call, name, "object"),
                "restored trigger is no longer addressable",
            )
        # Always obtain a fresh preview after restoring an unset trigger.
        await write(call, location, source_text)
        scripts.append((location, source_text))
    return scripts


async def prepare(call, expected_original):
    original = await graphs(call)
    previous = await existing_code(call, original)
    check(len(previous) == expected_original, "unexpected CustomCode count")
    # Exercise actual multiline programs on the disposable copy, then compare
    # the unmodified source before building anything or starting a simulation.
    for name, nodes in original.items():
        for node in nodes:
            if node["type"] != "CustomCode":
                continue
            location = target(name, node, "Code")
            initial = snapshot(await call(GET, **location))
            history, _ = await write(
                call, location, initial[1] + "\n// MCP round-trip check"
            )
            await call(RESTORE, history_id=history, confirm=True)
            check(
                snapshot(await call(GET, **location)) == initial,
                "existing script restore failed",
            )
    prefix = "Scripts_" + uuid4().hex[:10] + "_"
    flow = prefix + "Flow"
    scripts = await build_flow(call, flow)
    scripts += await build_line(call, prefix)
    saved = await graphs(call)
    check(saved == original | {flow: saved[flow]}, "existing graph changed")
    check(await existing_code(call, original) == previous, "existing scripts changed")
    return saved, previous, prefix, scripts


async def verify_reopened(call, saved, previous, prefix, scripts):
    flow = prefix + "Flow"
    original = {name: nodes for name, nodes in saved.items() if name != flow}
    check(await graphs(call) == saved, "save/reopen changed graph")
    check(await existing_code(call, original) == previous, "original script mismatch")
    for location, source in scripts:
        row = await call(GET, **location)
        check(row["kind"] == "script" and row["source"] == source, "lost saved code")
    await call("reset")
    check(await graphs(call) == saved, "reset changed graph")
    observations = {}
    for t, expected in [(1, [1, 0, 0]), (3, [0, 0, 1])]:
        await call("run_until", time=t, speed=1000)
        done = await call("wait_until_finished", timeout=45)
        check(done["time"] == t and not done["running"], "wrong stop time")
        nodes = {row["name"]: row for row in await read(call, flow)}
        counts = [
            nodes["Wait"]["token_count"],
            nodes["Left"]["tokens_in"],
            nodes["Right"]["tokens_in"],
        ]
        check(counts == expected, f"wrong routing at {t}: {counts}")
        created = (await call("get_labels", name=prefix + "Source"))["labels"].get(
            "Created"
        )
        received = (await call("get_labels", name=prefix + "Sink"))["labels"].get(
            "ReceivedAt"
        )
        check(
            created == 1 and received == (None if t == 1 else 2),
            f"trigger mismatch at {t}: {created}, {received}",
        )
        observations[t] = {
            "delay_left_right": counts,
            "created": created,
            "received_at": received,
        }
    check(await graphs(call) == saved, "simulation changed graph")
    return observations


async def phase(model, *, codex=False, saved=None, expected_original=7):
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
                # Journal only metadata. No saved model source code or tickets.
                print(json.dumps([op, {"session": instance}]), file=log, flush=True)
                data = await request(op, params)
                if op == "save_model_as_copy":
                    check(Path(data["source"]) == model, "wrong saved source")
                    print(json.dumps([op, data]), file=log, flush=True)
                    return data
                if op == "get_capabilities":
                    check(
                        data["bridge_version"] == 11 and data["server_build"] == "0.4.0",
                        "stale capabilities",
                    )
                    return data
                if "model_id" in data or op in (GET, PREVIEW, SET, RESTORE):
                    check(data["model_id"] == f"{instance}:{generation}", "wrong model")
                if op in (NEW, CREATE, DELETE, CONNECT, SET, RESTORE):
                    path = Path(data["history"]).resolve(strict=True)
                    check(
                        data["verified"] and path.parent == runtime / "history",
                        "missing history",
                    )
                    if op in (SET, RESTORE):
                        check(data["history_id"], "missing history ID")
                return data

            bound = await call("connect", instance_id=instance)
            check(
                bound["pid"] == child.pid
                and bound["bridge_version"] == 11
                and Path(bound["path"]).resolve(strict=True) == model
                and not bound["running"]
                and bound["time"] == 0,
                "invalid session",
            )
            await call("get_capabilities")
            await call("get_model_info")
            await call("list_objects", limit=1)
            await call("get_connections", limit=1)
            if saved is not None:
                return await verify_reopened(call, *saved)
            result = await prepare(call, expected_original)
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
    parser.add_argument(
        "--expected-original-scripts",
        type=int,
        default=7,
        help="Original CustomCode count",
    )
    args = parser.parse_args()
    folder = ROOT / "logs" / ("scripts_" + uuid4().hex)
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
            copy, saved = asyncio.run(
                phase(
                    model,
                    codex=args.check_codex,
                    expected_original=args.expected_original_scripts,
                )
            )
            before = digest(copy)
            results = asyncio.run(phase(copy, codex=args.check_codex, saved=saved))
            check(digest(copy) == before, "reopened file changed")
        finally:
            hashes = {
                "expected": original,
                "source": digest(source),
                "copy": digest(model),
            }
            (folder / "hashes.json").write_text(json.dumps(hashes), encoding="utf8")
            check(len(set(hashes.values())) == 1, "source or fixture overwritten")
    except Exception:  # noqa: BLE001 - keep private diagnostics in isolated logs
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
                "original_flows": len(saved[0]) - 1,
                "original_scripts": len(saved[1]),
                "restored_scripts": len(saved[1]),
                "written_fields": len(saved[3]),
                "object_fields_restored": sum(
                    len(fields.split()) for fields in OBJECT_FIELDS.values()
                ),
                "protected_nonempty_activity": True,
                "invalid_syntax_rejected": True,
                "replay_rejected": True,
                "numeric_restored": True,
                "unset_trigger_restored": True,
                "observations": results,
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
