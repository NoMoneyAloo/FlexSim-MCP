"""Register FlexSim MCP for the current user. Only remove unchanged, owned components."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = "FlexSim MCP 2027.lnk"


def codex_exe(explicit: str | None = None) -> Path:
    if explicit:
        return Path(explicit).resolve(strict=True)
    if found := shutil.which("codex.exe"):
        return Path(found).absolute()
    # The Desktop package does not necessarily add its CLI to an Explorer session's PATH.
    if os.name == "nt":
        import winreg

        key = (
            r"Software\Classes\Local Settings\Software\Microsoft\Windows"
            r"\CurrentVersion\AppModel\Repository\Packages"
        )
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as packages:
                names = [
                    winreg.EnumKey(packages, i)
                    for i in range(winreg.QueryInfoKey(packages)[0])
                ]
                for name in sorted(names, reverse=True):
                    if name.startswith("OpenAI.Codex_"):
                        with winreg.OpenKey(packages, name) as package:
                            folder = winreg.QueryValueEx(package, "PackageRootFolder")[
                                0
                            ]
                        cli = Path(folder) / "app" / "resources" / "codex.exe"
                        if cli.is_file():
                            return cli
        except OSError:
            pass
    raise RuntimeError(
        "找不到 Codex CLI。可使用 install.ps1 -Codex 指定 codex.exe 的完整路徑。"
    )


def desktop_dir() -> Path:
    import ctypes

    path = ctypes.create_unicode_buffer(260)
    if (
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, path)
        or not path.value
    ):
        raise RuntimeError("無法取得 Windows 桌面位置。")
    return Path(path.value)


def new_link(root: Path, target: Path) -> None:
    # Pass file names as data. Never interpolate a project or user path into PowerShell.
    script = r"""
$ErrorActionPreference = 'Stop'
$Shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($env:FSMCP_LINK)
$Shortcut.TargetPath = Join-Path $env:FSMCP_ROOT 'start.bat'
$Shortcut.WorkingDirectory = $env:FSMCP_ROOT
$Shortcut.Description = 'FlexSim MCP 2027'
$Shortcut.WindowStyle = 7
$Shortcut.Save()
"""
    powershell = (
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        path = Path(temp) / LINK
        subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
            check=True,
            timeout=30,
            env={**os.environ, "FSMCP_ROOT": str(root), "FSMCP_LINK": str(path)},
        )
        path.rename(target)  # Windows refuses to replace an existing shortcut.


def parse(raw: bytes) -> dict:
    return tomllib.loads(raw.decode("utf-8-sig"))


def mcp_block(codex: Path, home: Path, expected: dict) -> bytes:
    # Let the installed CLI serialize Windows paths. Don't let it reformat unrelated servers.
    with tempfile.TemporaryDirectory(dir=home, prefix="flexsim-stage-") as stage:
        subprocess.run(
            [
                codex,
                "mcp",
                "add",
                "flexsim",
                "--",
                expected["command"],
                *expected["args"],
            ],
            cwd=stage,
            env={**os.environ, "CODEX_HOME": stage},
            check=True,
            timeout=45,
            stdout=subprocess.PIPE,
        )
        raw = (Path(stage) / "config.toml").read_bytes()
    if parse(raw) != {"mcp_servers": {"flexsim": expected}}:
        raise RuntimeError("Codex 產生的 MCP 設定格式與預期不符，保留原設定。")
    return raw


def replace_file(path: Path, data: bytes) -> None:
    with tempfile.TemporaryDirectory(
        dir=path.parent, prefix="flexsim-write-"
    ) as folder:
        staged = Path(folder) / "new"
        staged.write_bytes(data)
        staged.replace(path)


def update_config(path: Path, old: bytes, new: bytes) -> None:
    if path.exists():
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        backup = path.with_name(f"config.toml.flexsim.{stamp}.bak")
        with backup.open("xb") as stream:
            stream.write(old)
        print(f"已備份 Codex 設定至 {backup}")
    if (path.read_bytes() if path.exists() else b"") != old:
        raise RuntimeError("Codex 設定在安裝期間已變更，保留最新版本。請重新執行。")
    replace_file(path, new)


def checked(path: Path) -> Path:
    if path.is_symlink() or path.is_junction():
        raise RuntimeError(f"保留連結，不修改 {path}")
    return path


def digest(path: Path) -> str:
    checked(path)
    fingerprint = hashlib.sha256()
    files = sorted(path.rglob("*")) if path.is_dir() else [path]
    for file in files:
        checked(file)
        fingerprint.update(file.relative_to(path).as_posix().encode("utf-8") + b"\0")
        if file.is_file():
            fingerprint.update(hashlib.sha256(file.read_bytes()).digest())
    return fingerprint.hexdigest()


def install_skill(src: Path, dest: Path, previous: str | None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix="flexsim-stage-") as tmp:
        new, old = Path(tmp) / "new", Path(tmp) / "old"
        shutil.copytree(src, new)
        if dest.exists():
            if digest(dest) != previous:
                raise RuntimeError(f"保留安裝期間已變更的 Skill {dest}")
            dest.rename(old)
        try:
            new.rename(dest)
        except OSError:
            if old.exists():
                old.rename(dest)
            raise


def configure(
    action: str,
    *,
    root: Path,
    user: Path,
    home: Path,
    desktop: Path,
    cli: str | None = None,
):
    file = checked(home / "config.toml")
    manifest = checked(home / "flexsim-mcp.install.json")
    personal = checked(user / ".agents" / "skills" / "flexsim")
    link = checked(desktop / LINK)
    state = (
        json.loads(manifest.read_text(encoding="utf-8"))
        if manifest.exists()
        else {"root": str(root)}
    )
    if Path(state["root"]) != root:
        raise RuntimeError("已偵測到其他位置的 FlexSim MCP，保留原安裝。")

    def remember(key, value=None):
        if value is None:
            state.pop(key, None)
        else:
            state[key] = value
        replace_file(manifest, json.dumps(state, indent=2).encode())

    raw = file.read_bytes() if file.exists() else b""
    config = parse(raw)
    servers = config.get("mcp_servers", {})
    desired = {
        "command": str(root / ".venv/Scripts/python.exe"),
        "args": [str(root / "run.py")],
    }
    if action == "install":
        source = root / "skills/flexsim"
        if not (source / "SKILL.md").is_file() or not all(
            Path(p).is_file()
            for p in [desired["command"], *desired["args"], root / "start.bat"]
        ):
            raise RuntimeError("專案缺少必要檔案，請先執行 install.bat。")
        current = digest(personal) if personal.exists() else None
        incoming = digest(source)
        if current and current not in (incoming, state.get("skill")):
            raise RuntimeError(f"保留已有的同名 Skill {personal}")
        if link.exists() and digest(link) != state.get("shortcut"):
            raise RuntimeError(f"保留已有的同名捷徑 {link}")
        # Codex stores per-tool approvals under the server. They belong to the
        # user. Compare only the registration and never rewrite those settings.
        if (
            "flexsim" in servers
            and {
                key: value
                for key, value in servers["flexsim"].items()
                if key != "tools"
            }
            != desired
        ):
            raise RuntimeError("保留既有的同名 MCP 伺服器 flexsim。")
        home.mkdir(parents=True, exist_ok=True)
        if "flexsim" not in servers:
            block = b"\n" + mcp_block(codex_exe(cli), home, desired)
            if parse(raw + block) != {
                **config,
                "mcp_servers": {**servers, "flexsim": desired},
            }:
                raise RuntimeError("合併後的設定異常，保留原設定。")
            update_config(file, raw, raw + block)
            remember("block", block.decode())
        if current != incoming:
            install_skill(source, personal, current)
            remember("skill", incoming)
        if not link.exists():
            new_link(root, link)
            remember("shortcut", digest(link))
        print(f"FlexSim MCP 已註冊。Skill 位於 {personal}，啟動捷徑位於 {link}。")
        return

    preserved = []
    if "block" in state:
        block = state["block"].encode()
        if "flexsim" not in servers:
            remember("block")
        elif servers["flexsim"] != desired or raw.count(block) != 1:
            preserved.append(file)
        else:
            new = raw.replace(block, b"", 1)
            del servers["flexsim"]
            if not servers and "mcp_servers" not in parse(new):
                config.pop("mcp_servers")
            if parse(new) != config:
                raise RuntimeError("移除 MCP 會影響其他設定，保留原設定。")
            update_config(file, raw, new)
            remember("block")
    for key, path in [("skill", personal), ("shortcut", link)]:
        if key not in state:
            continue
        if path.exists():
            if digest(path) != state[key]:
                preserved.append(path)
                continue
            if key == "skill":
                # Only unlink verified project files. Never recursively remove the skills directory.
                for child in sorted(path.rglob("*"), reverse=True):
                    if child.is_dir():
                        child.rmdir()
                    else:
                        child.unlink()
                path.rmdir()
            else:
                path.unlink()
        remember(key)
    if preserved:
        raise RuntimeError("以下項目已變更，已保留 " + ", ".join(map(str, preserved)))
    manifest.unlink(missing_ok=True)
    print("已移除本專案註冊的 MCP、Skill 及捷徑。保留模型、設定備份與專案目錄。")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "uninstall"])
    parser.add_argument("--codex")
    args = parser.parse_args()
    try:
        user = Path.home()
        home = Path(os.environ.get("CODEX_HOME") or user / ".codex").absolute()
        configure(
            args.action,
            root=ROOT,
            user=user,
            home=home,
            desktop=desktop_dir(),
            cli=args.codex,
        )
    except (
        OSError,
        ValueError,
        RuntimeError,
        KeyError,
        subprocess.SubprocessError,
    ) as error:
        print(f"設定未完成。{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
