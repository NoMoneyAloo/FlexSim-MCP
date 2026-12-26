"""Real stdio and FlexSim tests. Never attaches to a pre-existing instance."""

import argparse
import asyncio
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from flexsim_mcp import launcher

CHECK_CODEX = False
BLANK = "588a4f70745189a78ab67cadadd3639f064cf2984961c5ca7d9be4bc665b1bf1"


async def exercise(case, folder, model, instance, reload=False):
    params = StdioServerParameters(
        command=sys.executable, args=[str(ROOT / "run.py")], cwd=ROOT
    )
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        await session.initialize()

        async def call(op, expected=None, **kwargs):
            reply = await session.call_tool("flexsim_" + op, kwargs)
            out = reply.structuredContent
            with (folder / "results.jsonl").open("a", encoding="utf8") as file:
                print(
                    json.dumps([case, reload, op, out], ensure_ascii=False), file=file
                )
            if not out or reply.isError:
                raise RuntimeError(str(reply.content)[:500])
            if expected:
                assert (out.get("error") or {}).get("code") == expected, (expected, out)
                return
            if not out["ok"]:
                raise RuntimeError((op, out["error"]))
            return out["data"]

        bound = await call("connect", instance_id=instance)
        assert (
            Path(bound["path"]) == model
            and not bound["running"]
            and bound["bridge_version"] >= 3
        )
        assert bound["seconds_per_unit"] == 1 and not bound["warmup"]
        info = await call("get_model_info")
        assert reload or (not info["total"] and not info["time"])
        print(case, "reopen" if reload else "empty", instance, flush=True)
        if case == "smoke":
            print(await call("get_capabilities"))
            return
        if case == "resources":
            return await resources(call)
        if case == "schedule":
            return await schedule(call)
        if case == "custom":
            created = await call(
                "create_job_shop",
                products=[
                    {
                        "product": "零件甲",
                        "quantity": 3,
                        "route": [
                            {"station": 1, "seconds": 2.5},
                            {"station": 2, "seconds": 4},
                        ],
                    }
                ],
            )
            assert created["objects"] == 7
            await call(
                "set_table_cell",
                name="MCP_Route",
                row=1,
                col=2,
                value=2,
                expected="managed_table",
            )
            await call(
                "set_arrival_mode",
                name="Source1",
                mode="inter_arrival",
                expected="managed_schedule",
            )
            await call("reset")
            await call("run_until", time=40, speed=10000)
            await finish(call)
            result = await call("get_cycle_times")
            assert result["means"] == {"零件甲": 10.5}
            print("custom", result["means"], flush=True)
            return
        if not reload:
            created = await call("create_" + case)
            print(str(created)[:600], flush=True)
            await call("create_" + case, expected="requires_empty_model")
            await call("reset")
            backup = await call("save_model_as_copy", confirm_change_active_path=True)
            snap = folder / ("MCP_" + case + ".fsm")
            shutil.copyfile(backup["file"], snap)
            assert hashlib.sha256(snap.read_bytes()).hexdigest() == backup["sha256"]
            assert Path((await call("connect", instance_id=instance))["path"]) == Path(
                backup["file"]
            )
        await call("reset")
        if case == "job_shop":
            await call("get_cycle_times", expected="batch_incomplete")
        await call("run_until", time=2000, speed=100000)
        status = await finish(call)
        print("stopped", status["time"], flush=True)
        if case == "job_shop":
            measured = await call("get_cycle_times")
            print(measured["means"], measured["last_entry"], flush=True)
            assert measured["last_entry"] == 440 and len(measured["jobs"]) == 20
            assert [j["cycle_time"] for j in measured["jobs"]] == [
                225,
                235,
                245,
                255,
                265,
                120,
                145,
                170,
                195,
                240,
                285,
                330,
                375,
                420,
                440,
                220,
                265,
                310,
                355,
                400,
            ]
            if reload and CHECK_CODEX:
                output = await asyncio.to_thread(
                    subprocess.check_output,
                    [
                        sys.executable,
                        "-X",
                        "utf8",
                        str(ROOT / "scripts/check_codex.py"),
                        "--instance-id",
                        instance,
                        "--job-shop",
                    ],
                    cwd=ROOT,
                    timeout=110,
                )
                checked = json.loads(output)
                (folder / "codex.json").write_bytes(output)
                assert (
                    checked["ok"]
                    and checked["calls"]["flexsim_get_cycle_times"]["last_entry"] == 440
                )
                print(
                    "Codex",
                    checked["codex"],
                    checked["tools_found"],
                    len(checked["calls"]),
                    checked["skill"],
                    flush=True,
                )
        if case == "agv_grid":
            report = await call("get_agv_grid")
            print(
                "vehicle",
                report["vehicle"],
                "routes",
                report["routes"],
                "verified stops",
                report["stops_verified"],
                flush=True,
            )
            assert report["complete"]
        return None if reload else snap


async def finish(call):
    state = await call("wait_until_finished", timeout=12, return_on_empty=True)
    if state["running"]:
        assert state["pending_events"] == 0
        state = await call("stop")
    return state


async def resources(call):
    catalog = []
    while True:
        page = await call("list_library", offset=len(catalog), limit=100)
        catalog.extend(page["classes"])
        if page["next_offset"] is None:
            break
    kinds = [r["object_type"] for r in catalog if r["creatable"]]
    print("library", len(catalog), len(kinds), flush=True)
    assert len(kinds) == len(set(kinds)) == 39
    await call("create_table", name="Preserved", rows=2, cols=2)
    core = ["Source", "Queue", "Processor", "Sink"]
    await call(
        "create_objects",
        objects=[
            {"object_type": name, "name": name, "x": -6 + i * 4}
            for i, name in enumerate(core)
        ],
    )
    await call("connect_objects", source="Source", target="Queue")
    await call("preview_removal", expected="connected_object")
    await call("disconnect_objects", source="Source", target="Queue")
    token = (await call("preview_removal"))["confirmation_token"]
    await call("move_object", name="Queue", x=1, y=1)
    await call(
        "clear_model",
        confirm=True,
        confirmation_token=token,
        expected="removal_changed",
    )
    assert (await call("get_model_info"))["total"] == 4
    await call("move_object", name="Queue", x=-2, y=0)
    preview = await call("preview_removal")
    assert len(preview["targets"]) == 4
    token = preview["confirmation_token"]
    result = await call("clear_model", confirm=True, confirmation_token=token)
    assert result["removed"] == core and result["preserved_tables"] == ["Preserved"]
    await call(
        "clear_model",
        confirm=True,
        confirmation_token=token,
        expected="invalid_confirmation",
    )
    assert (await call("get_model_info"))["total"] == 0
    await call("create_object", object_type="Queue", name="Isolated")
    single = await call("preview_removal", name="Isolated")
    await call(
        "delete_object",
        name="Isolated",
        confirm=True,
        confirmation_token=single["confirmation_token"],
    )
    print("verified clear & delete", flush=True)
    kinds.sort(key=lambda k: not k.startswith("AGV::"))
    for i, kind in enumerate(kinds):
        try:
            row = await call(
                "create_object", object_type=kind, name=f"Part{i}", x=10 * i, y=3, z=1
            )
        except RuntimeError:
            print((await call("list_objects", limit=100))["objects"][-2:], flush=True)
            raise
        assert row["type"] == kind.rsplit("::", 1)[-1] and row["class_path"] == next(
            r["path"] for r in catalog if r["object_type"] == kind
        )
    allrows = (await call("list_objects", limit=100))["objects"]
    assert {r["name"] for r in allrows} >= {f"Part{i}" for i in range(len(kinds))}
    await call("preview_removal", expected="unsupported_object")
    print("verified creation", len(kinds), flush=True)


async def schedule(call):
    await call("create_object", object_type="Source", name="Feed")
    await call("create_object", object_type="Queue", name="Hold", x=4)
    await call("connect_objects", source="Feed", target="Hold")
    await call("get_arrival_schedule", name="Hold", expected="source_required")
    rows = [
        {"time": 0, "product": "A", "quantity": 5},
        {"time": 0, "product": "B", "quantity": 10},
        {"time": 2, "product": "C", "quantity": 5},
    ]
    await call(
        "set_arrival_schedule", name="Feed", rows=rows[::-1], expected="invalid_input"
    )
    await call("set_arrival_schedule", name="Feed", rows=rows)
    await call("set_arrival_mode", name="Feed", mode="inter_arrival")
    await call("set_arrival_mode", name="Feed", mode="schedule")
    await call("reset")
    await call("preview_removal", name="Feed", expected="pending_events")
    await call("run_until", time=5, speed=1000)
    await finish(call)
    await call(
        "set_arrival_schedule", name="Feed", rows=rows, expected="reset_required"
    )
    stats = await call("get_statistics")
    assert [o["input"] for o in stats["objects"] if o["name"] == "Hold"] == [20]
    print("native schedule delivered 20", flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("blank", type=Path)
    p.add_argument(
        "cases",
        nargs="+",
        choices=["smoke", "resources", "schedule", "custom", "job_shop", "agv_grid"],
    )
    global CHECK_CODEX
    p.add_argument("--check-codex", action="store_true")
    args = p.parse_args()
    CHECK_CODEX = args.check_codex
    if not __debug__ or hashlib.sha256(args.blank.read_bytes()).hexdigest() != BLANK:
        raise RuntimeError(
            "Expected the dedicated empty FlexSim 2027 test fixture and enabled assertions"
        )
    folder = ROOT / "logs" / ("v3_" + uuid4().hex[:10])
    folder.mkdir(parents=True)
    print(folder, flush=True)
    spawn = subprocess.Popen
    for case in args.cases:
        original = folder / ("MCP_empty_" + case + ".fsm")
        shutil.copyfile(args.blank, original)
        assert hashlib.sha256(original.read_bytes()).hexdigest() == BLANK
        model = original
        while model:
            children = []

            def track(*a, children=children, **kw):
                child = spawn(*a, **kw)
                children.append(child)
                return child

            try:
                with patch.object(launcher.subprocess, "Popen", track):
                    state = launcher.start(model, headless=True)
                assert (
                    len(children) == 1
                    and children[0].pid == state["pid"]
                    and children[0].poll() is None
                )
                model = asyncio.run(
                    exercise(
                        case, folder, model, state["instance_id"], model != original
                    )
                )
            finally:
                for child in children:
                    if child.poll() is None:
                        child.terminate()
                        child.wait(10)


if __name__ == "__main__":
    main()
