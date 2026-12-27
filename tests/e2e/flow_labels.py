"""Test native AssignLabels and label-based Decide on disposable FlexSim copies."""

import argparse
import asyncio
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from flow_graph import (
    CONNECT,
    CREATE,
    DELETE,
    DISCONNECT,
    NEW,
    RECONNECT,
    RENAME,
    ROOT,
    check,
    digest,
    graphs,
    phase,
    private_folder,
    read,
    reject,
    structure,
)

from scripts import target as script_target
from scripts import write as write_script


async def make_case(
    call, flow, *, value, match, port, exercise_edits=False, as_text=False
):
    await call(NEW, name=flow)
    nodes = {}

    async def create(title, kind, x, y, **options):
        await call(
            CREATE,
            name=flow,
            activity_name=title,
            activity_type=kind,
            x=x,
            y=y,
            **options,
        )
        node = (await read(call, flow))[-1]
        check(
            node["name"] == title and node["type"] == kind and not node["edges"],
            "wrong node",
        )
        check(
            all(node.get(k) == v for k, v in options.items()), f"wrong {kind} settings"
        )
        if kind == "AssignLabels":
            check(node["label_managed"] == 1, "native assignment not recognized")
        nodes[title] = node["id"]

    await create("Input", "InterArrivalSource", 240, 40, inter_arrival_time=5)
    if value is not None:
        await create(
            "Assign", "AssignLabels", 240, 60, label_name="McpLane", label_value=value
        )
    if as_text:
        # Start with a numeric zero so skipping the conversion would fail this case.
        await create("Convert", "CustomCode", 240, 110)
        location = script_target(flow, (await read(call, flow))[-1], "Code")
        await write_script(
            call, location, 'Token token=param(3);\ntoken.labels["McpLane"].value="0";'
        )
    await create(
        "Gate",
        "Decide",
        240,
        180,
        decision_label="McpLane",
        decision_value=match,
        decision_port=port,
    )
    await create("Left", "Sink", 80, 260)
    await create("Right", "Sink", 400, 260)

    def link(src, dst):
        return {
            "name": flow,
            "source_id": nodes[src],
            "target_id": nodes[dst],
            "expected_source": src,
            "expected_target": dst,
        }

    if exercise_edits:
        await create(
            "Spare", "AssignLabels", 420, 60, label_name="Test_0", label_value=0
        )
        await call(
            RENAME,
            name=flow,
            node_id=nodes["Spare"],
            expected_name="Spare",
            new_name="Trial",
        )
        nodes["Trial"] = nodes.pop("Spare")
        trial = (await read(call, flow))[-1]
        check(
            trial["name"] == "Trial" and trial["label_value"] == 0, "rename lost value"
        )
        await call(CONNECT, **link("Input", "Trial"))
        await reject(
            call,
            "connected_activity",
            DELETE,
            name=flow,
            node_id=nodes["Trial"],
            expected_name="Trial",
            confirm=True,
        )
        await call(
            RECONNECT,
            **link("Input", "Trial"),
            new_target_id=nodes["Assign"],
            expected_new_target="Assign",
        )
        await call(DISCONNECT, **link("Input", "Assign"))
        restored = await read(call, flow)
        check(not any(row["edges"] for row in restored), "disconnect failed")
        await call(
            DELETE,
            name=flow,
            node_id=nodes.pop("Trial"),
            expected_name="Trial",
            confirm=True,
        )
        check((await read(call, flow)) == restored[:-1], "delete changed another node")
    if value is not None:
        await call(CONNECT, **link("Input", "Assign"))
        downstream = "Convert" if as_text else "Gate"
        await call(CONNECT, **link("Assign", downstream))
        if as_text:
            await call(CONNECT, **link("Convert", "Gate"))
    else:
        await call(CONNECT, **link("Input", "Gate"))
    for target in ("Left", "Right"):
        await call(CONNECT, **link("Gate", target))
    result = await read(call, flow)
    rows = {row["name"]: row for row in result}
    if value is not None:
        check(
            rows["Input"]["edges"] == [{"kind": "next", "target": nodes["Assign"]}],
            "stack not connected",
        )
        check(
            rows["Assign"]["edges"]
            == [{"kind": "port", "target": nodes[downstream], "port": 1}],
            "assignment not wired",
        )
    check(
        rows["Gate"]["edges"]
        == [
            {"kind": "port", "target": nodes["Left"], "port": 1},
            {"kind": "port", "target": nodes["Right"], "port": 2},
        ],
        "branch order changed",
    )
    return structure(result)


async def prepare(call):
    expected = await graphs(call)
    unmanaged = [
        (name, node)
        for name, graph in expected.items()
        for node in graph
        if node["type"] == "AssignLabels"
    ]
    for name, node in unmanaged:
        check(
            node.get("label_managed") == 0
            and "label_name" not in node
            and "label_value" not in node,
            "pre-existing assignment incorrectly claimed",
        )
    if unmanaged:
        name, old = unmanaged[0]
        await reject(
            call,
            "unsupported_activity",
            RENAME,
            name=name,
            node_id=old["id"],
            expected_name=old["name"],
            new_name="McpUnsupportedProbe",
        )
    prefix = "McpLabels_" + uuid4().hex[:8]
    ports = {}
    for case, value, match, port, observed_port in [
        ("Match", -2.125, -2.125, 2, 2),
        ("Other", 7, 8, 2, 1),
        ("Zero", 0, 0, 1, 1),
        ("Missing", None, 0, 1, 2),
        ("Text", 0, 0, 1, 2),
    ]:
        name = prefix + case
        expected[name] = await make_case(
            call,
            name,
            value=value,
            match=match,
            port=port,
            exercise_edits=case == "Match",
            as_text=case == "Text",
        )
        ports[name] = (case, observed_port)
    check(await graphs(call) == expected, "original or constructed graph changed")
    return expected, ports, len(unmanaged)


async def observe(call, expected, ports, original_count):
    check(await graphs(call) == expected, "labels changed on save/reopen")
    await call("reset")
    check(await graphs(call) == expected, "labels changed on reset")
    counts = {}
    for t, total in ((1, 1), (11, 3)):
        await call("run_until", time=t, speed=1000)
        done = await call("wait_until_finished", timeout=45)
        check(not done["running"] and done["time"] == t, "unexpected stop")
        sample = {}
        for name, (case, expected_port) in ports.items():
            rows = await read(call, name)
            check(structure(rows) == expected[name], "flow changed during run")
            left, right = rows[-2:]
            sample[case] = [left["tokens_in"], right["tokens_in"]]
        print(json.dumps({"model_time": t, "left_right": sample}), flush=True)
        for case, port in ports.values():
            check(
                sample[case] == ([total, 0] if port == 1 else [0, total]),
                f"incorrect routing at {t} in {case}: {sample[case]}",
            )
        counts[t] = sample
    return {"prior_assignments_preserved": original_count, "counts": counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "model", type=Path, help="Trusted warehouse fixture, copied before opening"
    )
    parser.add_argument("--check-codex", action="store_true")
    args = parser.parse_args()
    src = args.model.resolve(strict=True)
    check(src.is_file() and src.suffix.lower() == ".fsm", "invalid fixture")
    before = digest(src)
    scratch = ROOT / "logs"
    scratch.mkdir(exist_ok=True)
    check(scratch.resolve() == scratch, "redirected fixture directory")
    with TemporaryDirectory(prefix="labels_", dir=scratch) as temp:
        folder = Path(temp) / "fixture"
        private_folder(folder)
        model = folder / "Labels.fsm"
        shutil.copyfile(src, model)
        check(not src.samefile(model) and digest(model) == before, "copy mismatch")
        try:
            reopened, saved = asyncio.run(
                phase(model, codex=args.check_codex, prepare=prepare)
            )
            baseline = digest(reopened)
            result = asyncio.run(
                phase(reopened, codex=args.check_codex, saved=saved, observe=observe)
            )
            check(digest(reopened) == baseline, "reopened file overwritten")
        finally:
            check(
                digest(src) == digest(model) == before, "source or input copy changed"
            )
    print(json.dumps(dict(result, ok=True, codex=args.check_codex, hashes_match=True)))


if __name__ == "__main__":
    sys.exit(main())
