"""在指定、空白、名稱以 MCP_ 開頭的 FlexSim 測試副本，透過實際 MCP stdio 執行兩輪實驗。"""

import argparse
import asyncio
import itertools
import json
import math
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[2]
END = 28_800
STATIONS = ["Processor1", "Processor2", "Processor3"]
NAMES = ["Source1", "Queue1", *STATIONS, "Sink1"]
OBJECTS = [
    {"name": name, "object_type": name[:-1], "x": -10 + 4 * i, "y": 1, "z": 0}
    for i, name in enumerate(NAMES)
]


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def constant(value):
    """Only compare a numeric literal. Never evaluate model expressions."""
    if isinstance(value, (int, float)):
        return value
    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", str(value), flags=re.DOTALL).strip()
    match = re.fullmatch(r"(?:return\s+)?([+-]?\d+(?:\.\d*)?)\s*;?", text)
    return float(match[1]) if match else None


def timestamp():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


class LineTest:
    def __init__(self, session, instance, model, stream):
        self.session = session
        self.instance = instance
        self.model = model
        self.stream = stream
        self.generation = None
        self.errors = {}

    async def call(self, operation, *, expect_error=None, **args):
        name = "flexsim_" + operation
        check(name in self.inputs, f"未註冊工具 {name}")
        schema = self.inputs[name]
        missing = set(schema.get("required", [])) - args.keys()
        extra = args.keys() - schema.get("properties", {}).keys()
        check(not missing and not extra, f"{name} 參數不符，缺少 {missing}，多出 {extra}")
        sent = timestamp()
        result = await self.session.call_tool(name, args, read_timeout_seconds=timedelta(seconds=115))
        payload = result.structuredContent
        record = {
            "sent": sent,
            "received": timestamp(),
            "tool": name,
            "arguments": args,
            "isError": result.isError,
            "result": payload,
        }
        if not payload or result.isError:
            record["content"] = [c.model_dump(mode="json") for c in result.content]
        self.stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.stream.flush()
        if expect_error:
            rejected = result.isError or (payload and payload.get("ok") is False)
            check(rejected, f"{name} 未拒絕預期錯誤 {expect_error}，詳見 calls.jsonl")
            error = (payload or {}).get("error") or record.get("content")
            check(error, f"{name} 未回報失敗原因")
            self.errors[expect_error] = error
            return
        check(
            not result.isError and payload and payload.get("ok") is True,
            f"{name} 失敗 {record.get('content') or (payload or {}).get('error')}",
        )
        data = payload["data"]
        if isinstance(data, dict):
            for obj in (data, payload):
                for key in ("instance_id", "session"):
                    if obj.get(key):
                        check(obj[key] == self.instance, "連線執行個體已改變")
                if self.generation is not None and "generation" in obj:
                    check(obj["generation"] == self.generation, "模型已切換")
        return data

    async def guard(self, empty=False):
        info = await self.call("get_model_info")
        check(Path(info["path"]) == self.model, f"模型路徑不符 {info['path']!r}")
        check(info["seconds_per_unit"] == 1 and info["warmup"] == 0, "驗收模型需為秒制，暖機時間須為零")
        check(info["running"] == 0, "驗收模型仍在運行")
        if self.generation is None:
            self.generation = info.get("generation")
        listing = await self.call("list_objects")
        rows = listing["objects"]
        check(info["total"] == listing["total"], "模型物件數在查詢期間發生變化")
        if empty:
            check(
                info["time"] == 0 and listing["total"] == 0 and rows == [],
                "模型非空或時間非零，停止測試",
            )
        else:
            check(listing["total"] == len(rows) == 6, "物件數量不符")
            found = {row["name"]: row for row in rows}
            check(set(found) == set(NAMES), "非驗收產線，停止測試")
            for spec in OBJECTS:
                row = found[spec["name"]]
                check(row["type"] == spec["object_type"], f"物件類型不符 {row['name']}")
                check(
                    row["position"] == [spec[k] for k in ("x", "y", "z")],
                    f"座標不符 {row['name']} {row['position']}",
                )
            return found

    async def setup(self):
        self.inputs = {t.name: t.inputSchema for t in (await self.session.list_tools()).tools}
        instances = (await self.call("list_instances"))["instances"]
        targets = [item for item in instances if item["instance_id"] == self.instance]
        check(
            len(targets) == 1 and Path(targets[0].get("path", "")) == self.model,
            "指定執行個體不存在、無法讀取或開啟的模型不符",
        )
        self.generation = targets[0]["generation"]
        connection = await self.call("connect", instance_id=self.instance)
        check(
            connection.get("instance_id", connection.get("session")) == self.instance,
            "無法驗證指定的 FlexSim 執行個體",
        )
        for op in (
            "ping",
            "get_version",
            "get_capabilities",
            "get_status",
            "get_time",
            "get_simulation_status",
        ):
            await self.call(op)
        await self.guard(empty=True)
        check(not (await self.call("get_connections"))["connections"], "已有連線")
        await self.call("create_objects", objects=OBJECTS)
        await self.guard()
        for old, new in [("Queue1", "待加工 區"), ("待加工 區", "Queue1")]:
            await self.call("rename_object", name=old, new_name=new)
            row = await self.info(new)
            check(row["name"] == new and row["type"] == "Queue", "重新命名驗證失敗")
        await self.call("connect_sequence", names=NAMES)
        await self.check_line()
        await self.labels()
        settings = {
            "Source1": {"InterArrivalTime": 10, "TimeZeroArrival": 1},
            "Queue1": {"MaxContent": 5000},
        }
        for station, duration in zip(STATIONS, (10, 15, 20)):
            settings[station] = {"MaxContent": 1, "SetupTime": 0, "ProcessTime": duration}
        for name, properties in settings.items():
            original = (await self.info(name))["properties"]
            if constant(original.get("UseTransport")) != 0:
                properties["UseTransport"] = 0
            for key, value in properties.items():
                await self.set_property(name, key, value)
        await self.check_line()
        await self.errors_and_controls()
        return settings

    async def info(self, name):
        result = await self.call("get_object_info", name=name)
        return result.get("object", result)

    async def set_property(self, name, key, value):
        await self.call("set_property", name=name, property_name=key, value=value)
        actual = (await self.info(name))["properties"][key]
        check(constant(actual) == value, f"{name}.{key} 應為 {value}，回讀為 {actual!r}")
        field = await self.call("get_property", name=name, property_name=key)
        check(field["value"] == actual, f"{name}.{key} 個別查詢與物件資訊不符")

    async def check_line(self):
        objects = await self.guard()
        links = (await self.call("get_connections"))["connections"]
        actual = [(r["source"], r["target"], r["output_port"], r["input_port"]) for r in links]
        expected = [(a, b, 1, 1) for a, b in itertools.pairwise(NAMES)]
        check(sorted(actual) == sorted(expected), f"連線方向或 Port 不符 {actual}")
        for source, target, _, _ in expected:
            check(objects[source]["outputs"] == [[1, target, 1]], f"{source} 輸出埠不符")
            check(objects[target]["inputs"] == [[1, source, 1]], f"{target} 輸入埠不符")
        validation = await self.call("validate_model")
        check(validation["checked"] == 6 and not validation["issues"], f"模型驗證失敗 {validation}")

    async def labels(self):
        args = {"name": "Processor2", "label": "Operation"}
        for op, value in (("create_label", 1), ("set_label", "加工 甲")):
            await self.call(op, **args, value=value)
            await self.call("get_label", **args)
            row = await self.info(args["name"])
            check(row["labels"].get("Operation") == value, "標籤值回讀失敗")
        await self.call("delete_label", **args)
        check("Operation" not in (await self.info(args["name"]))["labels"], "刪除標籤驗證失敗")

    async def errors_and_controls(self):
        await self.call("get_object_info", name="MCP_Not_Found", expect_error="missing_object")
        await self.call("create_object", **OBJECTS[0], expect_error="duplicate_name")
        await self.call(
            "connect_objects", source="Source1", target="Queue1", expect_error="duplicate_connection"
        )
        await self.call(
            "set_property",
            name="Processor1",
            property_name="NotAProperty",
            value=1,
            expect_error="unknown_property",
        )
        await self.call(
            "set_property",
            name="Processor1",
            property_name="ProcessTime",
            value=-1,
            expect_error="negative_time",
        )
        await self.check_line()
        await self.call("reset")
        await self.call("run_until", time=END, speed=1)
        check((await self.call("get_simulation_status"))["running"] == 1, "慢速啟動失敗")
        await self.call("wait_until_finished", timeout=1, expect_error="wait_timeout")
        active = await self.call("get_simulation_status")
        check(active["running"] == 1 and 0 <= active["time"] < END, "等待逾時後進度異常")
        await self.call("pause")
        check((await self.call("get_simulation_status"))["running"] == 0, "暫停失敗")
        speed = {"speed": 1} if "speed" in self.inputs["flexsim_run"]["properties"] else {}
        await self.call("run", **speed)
        check((await self.call("get_simulation_status"))["running"] == 1, "續跑失敗")
        await self.call("stop")
        check((await self.call("get_simulation_status"))["running"] == 0, "停止失敗")

    async def measure(self, settings):
        await self.guard()
        await self.call("reset")
        status = await self.call("get_simulation_status")
        check(status["time"] == 0 and status["running"] == 0, "重設未歸零")
        rows = await self.guard()
        for name, props in settings.items():
            for key, value in props.items():
                check(constant(rows[name]["properties"][key]) == value, f"重設後 {name}.{key} 不符")
        await self.call("run_until", time=END, speed=100000)
        await self.call("wait_until_finished", timeout=90)
        status = await self.call("get_simulation_status")
        check(status["time"] == END and status["running"] == 0, f"未如期停止 {status}")
        snap = await self.call("get_statistics")
        check(snap["time"] == snap["statistical_time"] == END, "統計期間不符")
        objects = {row["name"]: row for row in snap["objects"]}
        rate = await self.call("get_throughput", name="Sink1")
        wip = await self.call("get_wip")
        utilization = await self.call("get_utilization")
        await self.call("get_state_statistics")
        await self.call("get_average_staytime", name="Queue1")
        await self.call("get_object_statistics", name="Processor3")
        candidates = (await self.call("analyze_bottleneck"))["candidates"]
        actual = objects["Sink1"]["input"]
        check(actual == rate["total_input"] and actual > 0, "產出交叉核對失敗")
        durations = [settings[p]["ProcessTime"] for p in STATIONS]
        cycle = max(durations)
        first = sum(durations)
        expected = 1 + (END - first) // cycle
        fractions = {p["name"]: p["processing_utilization"] for p in utilization["processors"]}
        check(
            set(fractions) == set(STATIONS)
            and all(
                v is not None
                and 0 <= v <= 1
                and math.isclose(v, objects[p]["states"]["processing"] / END)
                for p, v in fractions.items()
            ),
            "稼動率與累計加工時間不符",
        )
        return {
            "time_seconds": snap["time"],
            "process_times_seconds": durations,
            "sink_input": actual,
            "items_per_hour": rate["items_per_hour"],
            "theory": {
                "first_completion": first,
                "cycle": cycle,
                "steady_items_per_hour": 3600 / cycle,
                "finite_count": expected,
                "difference": actual - expected,
            },
            "utilization": fractions,
            "bottleneck_candidates": candidates,
            "processors": {
                p: {k: objects[p][k] for k in ("input", "output", "states")} for p in STATIONS
            },
            "current_wip": wip["current_wip"],
            "average_wip": wip["average_wip"],
            "queue_average_content": objects["Queue1"]["average_content"],
            "queue_average_stay_seconds": objects["Queue1"]["average_staytime"],
        }

    async def run(self, report):
        settings = await self.setup()
        report["rejected_requests"] = self.errors
        before = report["baseline"] = await self.measure(settings)
        await self.guard()
        await self.set_property("Processor3", "ProcessTime", 12)
        settings["Processor3"]["ProcessTime"] = 12
        after = report["modified"] = await self.measure(settings)
        report["throughput_improvement_percent"] = 100 * (
            after["sink_input"] / before["sink_input"] - 1
        )
        report["delta"] = {
            key: after[key] - before[key]
            for key in (
                "sink_input",
                "items_per_hour",
                "current_wip",
                "average_wip",
                "queue_average_content",
                "queue_average_stay_seconds",
            )
            if before[key] is not None and after[key] is not None
        }
        for run, expected in ((before, "Processor3"), (after, "Processor2")):
            check(run["theory"]["difference"] == 0, "有限時間預期與實測不符，請檢查原始統計")
            check(run["bottleneck_candidates"] == [expected], "實測瓶頸與預期不符")


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance-id", required=True)
    parser.add_argument("--model", required=True, type=Path)
    args = parser.parse_args()
    model = args.model
    if not (
        model.is_absolute()
        and model.is_file()
        and model.name.startswith("MCP_")
        and model.suffix.lower() == ".fsm"
        and model.resolve() == model
    ):
        parser.error("請指定完整、未經連結轉址且現存的 MCP_*.fsm 專用測試副本路徑。")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid4().hex[:8]
    directory = ROOT / "logs" / "e2e" / stamp
    directory.mkdir(parents=True, exist_ok=False)
    print(directory, flush=True)
    report = {
        "started": timestamp(),
        "model": str(model),
        "passed": False,
        "client": "MCP Python SDK stdio",
        "calls": "calls.jsonl",
    }
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "run.py")], cwd=ROOT)
    try:
        with (directory / "calls.jsonl").open("x", encoding="utf-8") as stream:
            async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
                await session.initialize()
                harness = LineTest(session, args.instance_id, model, stream)
                await harness.run(report)
        report["passed"] = True
    except Exception as error:
        report["error"] = repr(error)
        raise
    finally:
        report["finished"] = timestamp()
        output = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
        (directory / "summary.json").write_text(output, encoding="utf-8")
        print(output)


if __name__ == "__main__":
    asyncio.run(main())
