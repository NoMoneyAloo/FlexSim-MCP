"""Exercise native storage and two-way paths on a disposable trusted fixture."""

import argparse
import asyncio
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from flow_build import owned_model, private_folder, transport
from inspection import ROOT, check, digest


async def exercise(model, codex):
    with owned_model(model) as (state, child):
        async with transport(codex) as request:
            inst = state["instance_id"]
            sessions = (await request("list_instances", {}))["instances"]
            check(
                any(
                    s["instance_id"] == inst
                    and s["pid"] == child.pid
                    and Path(s["path"]) == model
                    for s in sessions
                ),
                "private instance missing",
            )
            bound = await request("connect", {"instance_id": inst})
            check(
                not bound["running"]
                and bound["time"] == 0
                and Path(bound["path"]) == model
                and bound["pid"] == child.pid,
                "wrong model",
            )

            async def call(op, **kw):
                result = await request(op, kw)
                if "model_id" in result:
                    check(result["model_id"] == bound["model_id"], "model switched")
                return result

            await call("ping")
            await call("get_status")
            caps = await call("get_capabilities")
            check(
                caps["bridge_version"] == 11
                and caps["bridge_build"] == caps["server_build"] == "0.4.0"
                and all(
                    caps[f]
                    for f in (
                        "geometry",
                        "rack_dimensions",
                        "layout",
                        "storage_grid",
                        "storage_contents",
                        "guideways",
                    )
                ),
                "missing storage features",
            )
            await call("get_model_info")
            for op in ("list_objects", "get_connections", "get_geometry"):
                offset = 0
                while offset is not None:
                    page = await call(op, offset=offset, limit=100)
                    offset = page["next_offset"]
            prefix = "Storage_" + uuid4().hex[:10]
            names = [prefix + str(i) for i in range(3)]
            specs = []
            for i, (kind, bays, nlevels, width, height) in enumerate(
                [
                    ("Rack", 2, 6, 1.6, 1.2),
                    ("Rack", 2, 7, 1.6, 7.2 / 7),
                    ("FloorStorage", 50, 5, 1.4, 1.5),
                ]
            ):
                name = names[i]
                await call(
                    "create_object", object_type=kind, name=name, x=200 * i, y=-200
                )
                specs.append(
                    {
                        "name": name,
                        "object_type": kind,
                        "bottom_center": [200 * i, -200, 0],
                        "storage": {
                            "bays": bays,
                            "levels": nlevels,
                            "bay_size": width,
                            "level_size": height,
                            "confirm_empty_regrid": True,
                        },
                    }
                )
            specs[1]["storage"].update(depth=1.7, slots_per_bay=2)
            original = await call("get_layout", names=names)
            check(len(original["items"]) == 3, "lookup")
            check(
                (await call("configure_layout", items=specs))["verified"],
                "unverified layout",
            )
            segments = [
                {"name": prefix + "H", "start": [0, -300, 9], "end": [8, -300, 9]},
                {"name": prefix + "V", "start": [8, -300, 9], "end": [8, -290, 9]},
            ]
            check(
                (await call("create_guideways", segments=segments))["verified"],
                "unverified paths",
            )
            await call("reset")
            for name, slots in zip(names, [12, 28, 250], strict=True):
                row = (await call("get_geometry", name=name))["items"][0]
                if slots == 28:
                    check(
                        all(
                            abs(a - b) < 1e-5
                            for a, b in zip(
                                row["storage"]["first_slot_size"],
                                [0.8, 1.7, 7.2 / 7],
                                strict=True,
                            )
                        ),
                        "slot width or depth changed",
                    )
                check(
                    row["storage"]["storable_slots"] == slots
                    and row["storage"]["empty"]
                    and row["status"] == "ok",
                    "capacity",
                )
                check(
                    (await call("get_storage_contents", name=name))["total"] == 0,
                    "nonempty",
                )
            roads = await call("get_layout", names=[seg["name"] for seg in segments])
            check(all(r["two_way"] for r in roads["items"]), "path reset")
            return {"capacity": [12, 28, 250], "paths": 2, "codex": codex}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--check-codex", action="store_true")
    args = parser.parse_args()
    source = args.model.resolve(strict=True)
    check(source.is_file() and source.suffix.lower() == ".fsm", "invalid source")
    before = digest(source)
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    check(logs.resolve() == logs, "redirected logs")
    with TemporaryDirectory(dir=logs, prefix="storage_") as folder:
        private = Path(folder) / "fixture"
        private_folder(private)
        model = private / "Storage.fsm"
        shutil.copyfile(source, model)
        try:
            result = asyncio.run(exercise(model, args.check_codex))
        finally:
            check(digest(model) == before == digest(source), "files changed")
    print(json.dumps(result | {"ok": True, "hashes_match": True}))


if __name__ == "__main__":
    main()
