"""Serialized, one-shot local IPC with bounded waits. No TCP listener."""

import json
import msvcrt
import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import psutil
import win32api
import win32con
import win32security as security

from .config import RUNTIME, TIMEOUT


class BridgeError(Exception):
    def __init__(self, code, message="", **details):
        super().__init__(message or code)
        self.code, self.details = code, details


def private_folder(directory: Path):
    directory.mkdir(parents=True, exist_ok=False)
    token = security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    sid = security.GetTokenInformation(token, security.TokenUser)[0]
    acl = security.ACL()
    acl.AddAccessAllowedAceEx(security.ACL_REVISION, 3, win32con.GENERIC_ALL, sid)
    security.SetNamedSecurityInfo(
        str(directory),
        security.SE_FILE_OBJECT,
        security.DACL_SECURITY_INFORMATION | security.PROTECTED_DACL_SECURITY_INFORMATION,
        None,
        None,
        acl,
        None,
    )


def alive(info):
    try:
        proc = psutil.Process(info["pid"])
        return abs(proc.create_time() - info["created"]) < 0.01 and Path(proc.exe()) == Path(
            info["exe"]
        )
    except (OSError, psutil.Error, KeyError, TypeError):
        return False


def instances():
    result = []
    for f in RUNTIME.glob("*/instance.json"):
        try:
            info = json.loads(f.read_bytes())
            if f.parent.name == info["instance_id"] and alive(info):
                result.append(info)
        except (OSError, ValueError, KeyError):
            continue
    return result


@contextmanager
def exclusive(directory, deadline):
    with (directory / "lock").open("a+b") as lock:
        while True:
            try:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise BridgeError("bridge_busy")
                time.sleep(0.04)
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def exchange(info, generation, op, params, timeout=TIMEOUT):
    if not alive(info):
        raise BridgeError("instance_closed", "FlexSim 執行個體已結束或無法存取")
    session = info["instance_id"]
    directory = RUNTIME / session
    deadline = time.monotonic() + timeout
    with exclusive(directory, deadline):
        error = directory / "error.txt"
        if error.exists():
            raise BridgeError(error.read_text(encoding="utf-8"))
        seq_file = directory / "sequence"
        seq = int(seq_file.read_text()) + 1 if seq_file.exists() else 1
        seq_file.write_text(str(seq))
        op_id = uuid.uuid4().hex
        body = {"name": "", "other": "", "key": "", "limit": 100, "offset": 0} | params
        body.update(
            id=op_id,
            op=op,
            session=session,
            seq=seq,
            generation=generation,
            expires=time.time() + max(0, deadline - time.monotonic() - 0.1),
        )
        payload = json.dumps(body, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        if len(payload) > 30000:
            raise BridgeError("request_too_large")
        path = directory / "request.json"
        tmp = directory / (op_id + ".tmp")
        tmp.write_text(payload, encoding="ascii")
        os.replace(tmp, path)
        try:
            while time.monotonic() < deadline:
                time.sleep(0.02)
                try:
                    data = json.loads((directory / "response.json").read_bytes())
                except (ValueError, OSError):
                    continue  # writer may not yet have closed the file
                if data.get("session") != session or data.get("id") != op_id:
                    continue
                if data.get("error"):
                    raise BridgeError(data["error"], operation_id=op_id)
                return data
            raise BridgeError(
                "timeout", "未收到回覆，結果未定。請先重讀模型，勿重送修改。", operation_id=op_id
            )
        finally:
            for _ in range(4):
                try:
                    path.unlink(missing_ok=True)
                    break
                except PermissionError:
                    time.sleep(0.02)
