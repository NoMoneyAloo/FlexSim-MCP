"""Installer tests always use an isolated user, Codex home, and desktop."""

import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "flexsim_configure", Path(__file__).resolve().parents[2] / "scripts/configure.py"
)
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


@pytest.fixture()
def layout(tmp_path):
    root = tmp_path / "專案 2027"
    user = tmp_path / "User"
    desktop, home = user / "Desktop", user / ".codex"
    for directory in (
        desktop,
        home,
        root / ".venv/Scripts",
        root / "skills/flexsim/references",
    ):
        directory.mkdir(parents=True)
    for file in (
        "run.py",
        ".venv/Scripts/python.exe",
        "start.bat",
        "skills/flexsim/SKILL.md",
    ):
        (root / file).touch()
    (home / "config.toml").write_bytes(
        b'# keep\r\n[mcp_servers.other]\r\ncommand = "existing"'
    )
    return {"root": root, "user": user, "home": home, "desktop": desktop}


@pytest.fixture()
def shim(monkeypatch):
    def block(cli, home, expected):
        return (
            "[mcp_servers.flexsim]\n"
            f"command = {json.dumps(expected['command'], ensure_ascii=False)}\n"
            f"args = {json.dumps(expected['args'], ensure_ascii=False)}\n"
        ).encode()

    monkeypatch.setattr(setup, "mcp_block", block)
    monkeypatch.setattr(setup, "codex_exe", lambda arg: "test")
    monkeypatch.setattr(
        setup, "new_link", lambda root, path: path.write_bytes(b"owned")
    )


def test_install_twice_upgrade_remove_preserves_other_changes(layout, shim):
    config = layout["home"] / "config.toml"
    before = config.read_bytes()
    setup.configure("install", **layout)
    once = config.read_bytes()
    setup.configure("install", **layout)
    assert config.read_bytes() == once
    backups = list(layout["home"].glob("*.bak"))
    assert len(backups) == 1 and backups[0].read_bytes() == before
    source = layout["root"] / "skills/flexsim/SKILL.md"
    target = layout["user"] / ".agents/skills/flexsim/SKILL.md"
    source.write_bytes(b"upgraded")
    setup.configure("install", **layout)
    assert target.read_bytes() == b"upgraded"
    later = b'\n[mcp_servers.later]\ncommand = "added"\n'
    config.write_bytes(once + later)
    setup.configure("uninstall", **layout)
    setup.configure("uninstall", **layout)
    assert config.read_bytes() == before + later
    assert not target.exists()
    assert not (layout["desktop"] / setup.LINK).exists()
    assert (layout["root"] / ".venv/Scripts/python.exe").exists()


@pytest.mark.parametrize("conflict", ["skill", "config", "shortcut"])
def test_preserve_conflicts(layout, shim, conflict):
    config = layout["home"] / "config.toml"
    if conflict == "skill":
        skill = layout["user"] / ".agents/skills/flexsim"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_bytes(b"existing")
    elif conflict == "config":
        config.write_bytes(b'[mcp_servers.flexsim]\ncommand = "foreign"')
    else:
        (layout["desktop"] / setup.LINK).write_bytes(b"existing")
    before = config.read_bytes()
    with pytest.raises(RuntimeError):
        setup.configure("install", **layout)
    assert config.read_bytes() == before
    assert not (layout["home"] / "flexsim-mcp.install.json").exists()


def test_skill_update_preserves_codex_tool_settings(layout, shim):
    setup.configure("install", **layout)
    config = layout["home"] / "config.toml"
    original = (
        config.read_bytes()
        + b'\n[mcp_servers.flexsim.tools.flexsim_get_time]\napproval_mode = "prompt"\n'
    )
    config.write_bytes(original)
    (layout["root"] / "skills/flexsim/SKILL.md").write_bytes(b"next release")
    setup.configure("install", **layout)
    assert config.read_bytes() == original
    assert (
        layout["user"] / ".agents/skills/flexsim/SKILL.md"
    ).read_bytes() == b"next release"


def test_preserve_edited_components(layout, shim):
    setup.configure("install", **layout)
    config = layout["home"] / "config.toml"
    edited = config.read_bytes() + b"enabled = false\n"
    config.write_bytes(edited)
    local = layout["user"] / ".agents/skills/flexsim/local.md"
    local.write_bytes(b"custom")
    with pytest.raises(RuntimeError):
        setup.configure("uninstall", **layout)
    assert config.read_bytes() == edited
    assert local.read_bytes() == b"custom"
    assert not (layout["desktop"] / setup.LINK).exists()


@pytest.mark.skipif(os.name != "nt", reason="Requires Windows Codex and WScript.Shell")
def test_cli_and_shortcut_in_isolated_home(layout):
    try:
        cli = setup.codex_exe()
    except RuntimeError:
        pytest.skip("Codex CLI is not installed")
    setup.configure("install", **layout)
    env = {**os.environ, "CODEX_HOME": str(layout["home"])}
    result = subprocess.run(
        [cli, "mcp", "get", "flexsim", "--json"],
        cwd=layout["home"],
        env=env,
        capture_output=True,
        timeout=30,
        check=True,
    )
    transport = json.loads(result.stdout)["transport"]
    assert transport["type"] == "stdio"
    assert transport["command"] == str(layout["root"] / ".venv/Scripts/python.exe")
    assert transport["args"] == [str(layout["root"] / "run.py")]
    assert (layout["desktop"] / setup.LINK).is_file()
    setup.configure("uninstall", **layout)
