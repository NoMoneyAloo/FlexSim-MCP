"""Verify the installed Codex client and read-only FlexSim MCP calls without an LLM turn."""

import argparse
import asyncio
import json
import re
import sys

from configure import ROOT, codex_exe

CALLS = (
    "flexsim_connect",
    "flexsim_get_model_info",
    "flexsim_get_capabilities",
    "flexsim_list_objects",
    "flexsim_get_connections",
    "flexsim_get_statistics",
    "flexsim_get_version",
    "flexsim_get_time",
    "flexsim_get_simulation_status",
    "flexsim_get_model_summary",
    "flexsim_validate_model",
    "flexsim_get_utilization",
    "flexsim_get_wip",
    "flexsim_get_throughput",
    "flexsim_analyze_bottleneck",
)


class AppServer:
    """One ephemeral thread keeps requests on the same MCP session."""

    def __init__(self, proc):
        self.proc = proc
        self.seq = 0

    async def send(self, message):
        self.proc.stdin.write(json.dumps(message).encode() + b"\n")
        await self.proc.stdin.drain()

    async def request(self, method, params):
        self.seq += 1
        await self.send({"id": self.seq, "method": method, "params": params})
        while line := await self.proc.stdout.readline():
            packet = json.loads(line)
            if "method" in packet:
                if "id" in packet:
                    raise RuntimeError(
                        f"{method} 要求額外授權或互動，本檢查不會自動同意。"
                    )
                continue
            if packet.get("id") == self.seq:
                if "error" in packet:
                    raise RuntimeError(f"{method} RPC {packet['error'].get('code')}")
                return packet["result"]
        raise RuntimeError(f"Codex 於 {method} 期間結束。")

    async def catalog(self, thread_id):
        while True:
            result = await self.request(
                "mcpServerStatus/list",
                {
                    "threadId": thread_id,
                    "serverName": "flexsim",
                    "detail": "toolsAndAuthOnly",
                },
            )
            rows = [r for r in result["data"] if r["name"] == "flexsim"]
            if len(rows) != 1:
                raise RuntimeError("此 Codex 工作階段沒有唯一的 flexsim 註冊。")
            row = rows[0]
            if row["tools"]:
                return {t["name"]: t for t in row["tools"].values()}
            status = row.get("runtimeStatus")
            if match := re.search(r"os error (\d+)", row.get("toolsError") or ""):
                raise RuntimeError(
                    f"Codex 無法啟動 flexsim，Windows 錯誤碼 {match[1]}。"
                )
            if row.get("toolsError") or status not in {None, "notStarted", "starting"}:
                raise RuntimeError(f"Codex 未取得 flexsim 工具。狀態為 {status}。")
            await asyncio.sleep(0.4)

    async def read(self, thread_id, tool, arguments):
        result = await self.request(
            "mcpServer/tool/call",
            {
                "threadId": thread_id,
                "server": "flexsim",
                "tool": tool,
                "arguments": arguments,
            },
        )
        if result.get("isError"):
            raise RuntimeError(f"{tool} 回傳 MCP 錯誤。")
        body = result.get("structuredContent")
        if body is None:
            body = json.loads(result["content"][0]["text"])
        if body.get("ok") is not True:
            error = body.get("error")
            code = error.get("code") if isinstance(error, dict) else "invalid_response"
            raise RuntimeError(f"{tool} 回傳 {code}。")
        return body["data"]


def summarize(tool, data):
    # Keep console output bounded and avoid printing label values, code, and unrelated server data.
    fields = (
        "instance_id",
        "version",
        "model_name",
        "time",
        "unit",
        "state",
        "generation",
        "bridge_build",
        "bridge_version",
        "last_entry",
        "overall_mean",
        "total",
        "next_offset",
    )
    summary = {
        k: data[k]
        for k in fields
        if k in data and not isinstance(data[k], (list, dict))
    }
    if tool == "flexsim_list_objects":
        summary["names"] = [row["name"] for row in data["objects"][:12]]
        summary["process_times"] = {
            row["name"]: value
            for row in data["objects"][:12]
            if isinstance(
                value := row.get("properties", {}).get("ProcessTime"), (int, float)
            )
        }
    elif tool == "flexsim_get_connections":
        if "connections" in data:
            summary["returned"] = len(data["connections"])
            summary["flow"] = [
                [edge["source"], edge["target"]] for edge in data["connections"][:12]
            ]
    elif tool == "flexsim_get_statistics":
        summary["observations"] = [
            {
                k: row[k]
                for k in ("name", "input", "output", "processing_utilization")
                if k in row
            }
            for row in data["objects"][:12]
        ]
    for key in (
        "classes_in_page",
        "issues",
        "total_input",
        "items_per_hour",
        "current_wip",
        "average_wip",
        "candidates",
    ):
        if key in data:
            summary[key] = data[key]
    if "processors" in data:
        summary["processing_utilization"] = {
            row["name"]: row.get("processing_utilization") for row in data["processors"]
        }
    return summary


async def verify(app, instance_id, report):
    result = await app.request(
        "initialize",
        {
            "clientInfo": {"name": "flexsim_mcp_check", "version": "1.0.0"},
            "capabilities": {"experimentalApi": True, "explicitGatewayOauth": True},
        },
    )
    await app.send({"method": "initialized"})
    version = re.search(r"\d+\.\d+\.\d+", result["userAgent"])
    report["codex"] = version[0] if version else "initialized"
    result = await app.request(
        "skills/list", {"cwds": [str(ROOT)], "forceReload": True}
    )
    skills = [
        s
        for row in result["data"]
        for s in row["skills"]
        if s["name"] == "flexsim" and s["enabled"]
    ]
    report["skill"] = [{"name": "flexsim", "scope": s["scope"]} for s in skills]
    result = await app.request(
        "thread/start", {"cwd": str(ROOT), "ephemeral": True, "sandbox": "read-only"}
    )
    thread_id = result["thread"]["id"]
    tools = await app.catalog(thread_id)
    report["tools_found"] = len(tools)
    missing = sorted(set(CALLS) - tools.keys())
    if missing:
        raise RuntimeError(f"Codex 未發現 {', '.join(missing)}")
    schema = tools["flexsim_connect"]["inputSchema"]["properties"]["instance_id"]
    if schema.get("type") == "integer":
        instance_id = int(instance_id)
    report["calls"] = {}
    calls = list(CALLS)
    for tool in calls:
        params = {"instance_id": instance_id} if tool == "flexsim_connect" else {}
        if tool == "flexsim_get_arrival_schedule":
            params = {"name": "Source1"}
        data = await app.read(thread_id, tool, params)
        if str(data.get("instance_id", data.get("session", instance_id))) != str(
            instance_id
        ):
            raise RuntimeError("目前執行個體與指定目標不同。")
        report["calls"][tool] = summarize(tool, data)
        if tool == "flexsim_connect" and data.get("bridge_version", 0) >= 3:
            calls.append("flexsim_list_library")
            if report.get("check_job_shop"):
                calls.extend(
                    ("flexsim_get_arrival_schedule", "flexsim_get_cycle_times")
                )
    if not skills:
        raise RuntimeError("Codex 未找到已啟用的 flexsim Skill。")


async def run(args):
    report = {"ok": False, "transport": "codex app-server stdio"}
    report["check_job_shop"] = args.job_shop
    proc = await asyncio.create_subprocess_exec(
        codex_exe(args.codex),
        "app-server",
        "--stdio",
        cwd=ROOT,
        limit=16 * 1024 * 1024,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(args.timeout):
            await verify(AppServer(proc), args.instance_id, report)
        report["ok"] = True
    except TimeoutError:
        report["error"] = f"超過 {args.timeout} 秒。"
    except (
        RuntimeError,
        KeyError,
        TypeError,
        ValueError,
        IndexError,
        OSError,
        AttributeError,
    ) as exc:
        report["error"] = (
            str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        )
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.communicate(), timeout=5)
        except TimeoutError:
            proc.kill()
            await proc.wait()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--job-shop", action="store_true", help="Also read a finished MCP job shop"
    )
    parser.add_argument("--codex", help="Path to codex.exe")
    parser.add_argument("--instance-id", required=True)
    parser.add_argument(
        "--timeout", type=int, default=90, help="Total timeout in wall-clock seconds"
    )
    arguments = parser.parse_args()
    if not arguments.instance_id.strip() or not 1 <= arguments.timeout <= 600:
        parser.error(
            "--instance-id must be non-empty and --timeout must be in [1, 600]."
        )
    try:
        sys.exit(asyncio.run(run(arguments)))
    except (OSError, RuntimeError) as error:
        sys.exit(f"無法啟動 Codex。{error}")
