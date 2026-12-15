"""Regression for the native New command. Never connects to a running user session.

Run with the project Python executable. This exercises the same bootstrap and
hello as start.bat in a dedicated no-GUI process. The separate visible check
for the actual units dialog is documented in docs/NEW_MODEL.md.
"""

import json
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from flexsim_mcp.config import RUNTIME, installation
from flexsim_mcp.launcher import bridge_source
from flexsim_mcp.protocol import private_folder


def snapshot(step):
    return """
{
    Map snapshot;
    snapshot["step"]="@STEP@";
    snapshot["standardviews"]=objectexists(views().find("standardviews"));
    snapshot["active"]=objectexists(views().find("active"));
    snapshot["environment"]=objectexists(views().find("environment"));
    fileopen("__FOLDER__/native.jsonl","a");
    fpt(JSON.stringify(snapshot)); fpr(); fileclose();
}
""".replace("@STEP@", step)


def main():
    session = uuid4().hex
    folder = RUNTIME / session
    private_folder(folder)
    exe = Path(installation()["exe"])
    startup = (ROOT / "bridge/bootstrap.fs").read_text(encoding="utf8").rstrip()
    if not startup.endswith("return 0;"):
        raise RuntimeError("Review test insertion point after bootstrap changes")
    # The test only runs in a new, empty /nogui process. No model is supplied.
    prefix = 'if(currentfile()!="" || model().subnodes.length>2)return 0;\n'
    probe = (
        prefix
        + snapshot("before")
        + startup.removesuffix("return 0;")
        + snapshot("bootstrap")
        + "\nworker.evaluate();\n"
        + snapshot("hello")
        + '\nif(currentfile()=="" && model().subnodes.length<=2)cmdnew();\n'
        + snapshot("new")
        + "\ncmdexit();\n"
    )
    for name, code in (
        ("probe.fs", probe),
        ("worker.fs", bridge_source("worker.fs")),
    ):
        code = code.replace("__FOLDER__", folder.as_posix()).replace("__SESSION__", session)
        (folder / name).write_text(code, encoding="utf8")
    req = {
        "op": "hello",
        "id": "probe",
        "session": session,
        "expires": time.time() + 50,
        "seq": 1,
        "generation": 0,
        "name": "",
        "other": "",
        "key": "",
    }
    (folder / "request.json").write_text(json.dumps(req), encoding="ascii")
    result = subprocess.run(
        [
            str(exe),
            "/maintenance",
            "nogui_disablemsg_runscript",
            "/scriptpath",
            str(folder / "probe.fs"),
        ],
        cwd=exe.parent,
        timeout=55,
        check=True,
    )
    rows = [json.loads(line) for line in (folder / "native.jsonl").read_text().splitlines()]
    print(json.dumps(rows, indent=2))
    response = json.loads((folder / "response.json").read_bytes())
    if (
        result.returncode
        or response.get("id") != "probe"
        or response.get("session") != session
        or response.get("error")
        or response.get("unit") != "second"
    ):
        raise RuntimeError("No valid initial handshake")
    if [r["step"] for r in rows] != ["before", "bootstrap", "hello", "new"]:
        raise RuntimeError("Incomplete native command test")
    for row in rows:
        if any(row[key] != 1 for key in ("standardviews", "active", "environment")):
            raise RuntimeError(f"Native VIEW paths missing at {row['step']}")
    print("PASS native VIEW paths before and after bootstrap, hello and cmdnew")


if __name__ == "__main__":
    main()
