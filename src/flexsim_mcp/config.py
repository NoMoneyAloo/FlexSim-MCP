import os
import winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = Path(os.environ["LOCALAPPDATA"]) / "FlexSimMCP" / "sessions"
TIMEOUT = 6.0


def installation():
    key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        with winreg.OpenKey(hive, key) as parent:
            for index in range(winreg.QueryInfoKey(parent)[0]):
                try:
                    with winreg.OpenKey(parent, winreg.EnumKey(parent, index)) as sub:
                        if not winreg.QueryValueEx(sub, "DisplayName")[0].startswith(
                            "Autodesk FlexSim 2027"
                        ):
                            continue
                        path = Path(winreg.QueryValueEx(sub, "InstallLocation")[0])
                        ver = winreg.QueryValueEx(sub, "DisplayVersion")[0]
                        for base in (path, path / "FlexSim 2027"):
                            exe = base / "program/flexsim.exe"
                            if exe.is_file():
                                return {"exe": str(exe), "version": ver}
                except OSError:
                    continue
    raise FileNotFoundError("Autodesk FlexSim 2027 安裝資訊不存在")
