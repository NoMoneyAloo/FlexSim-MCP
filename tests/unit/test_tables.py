"""Offline table contract and file safety tests. This adapter never launches FlexSim."""

import csv
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import validate_call

from flexsim_mcp.protocol import BridgeError
from flexsim_mcp.tools import tables


class TableFixture:
    def __init__(self):
        self.tables = {}
        self.history = []
        self.writes = 0
        self.ignore_write = False

    def before(self, operation, previous):
        self.history.append((operation, deepcopy(previous)))
        return f"snapshot-{len(self.history)}"

    def request(self, operation, **params):
        if operation == "tables":
            return {"tables": list(self.tables)}
        name = params["name"]
        if operation == "create_table":
            rows, cols = params["rows"], params["cols"]
            self.tables[name] = dict(
                params,
                values=[[0] * cols for _ in range(rows)],
                row_headers=[""] * rows,
                column_headers=[""] * cols,
            )
        elif operation == "write_table":
            self.writes += 1
            if not self.ignore_write:
                self.tables[name].update(deepcopy(params))
        elif operation != "read_table":
            raise AssertionError(f"Unexpected call {operation}")
        return deepcopy(self.tables[name])


@pytest.fixture
def api(monkeypatch, tmp_path):
    tools = {}
    bridge = TableFixture()
    monkeypatch.setattr(tables, "ROOT", (tmp_path / "中文 專案").resolve())

    def capture(fn):
        tools[fn.__name__.removeprefix("flexsim_")] = validate_call(fn)
        return fn

    tables.register(capture, bridge)
    return tools, bridge


def test_create_duplicate_and_identity(api):
    tools, bridge = api
    result = tools["create_table"]("工單 A", 8, 50)
    assert result["history"] == "snapshot-1"
    assert tools["list_tables"]()["tables"] == ["工單 A"]
    assert tools["get_table"]("工單 A")["cols"] == 50
    with pytest.raises(BridgeError, match="duplicate_table"):
        tools["create_table"]("工單 a", 1, 1)
    with pytest.raises(ValueError):
        tools["create_table"]("Too large", 9, 50)
    with pytest.raises(ValueError):
        tools["create_table"]("invalid/path", 1, 1)
    assert len(bridge.history) == 1


def test_cell_preserves_headers_and_other_values(api):
    tools, bridge = api
    tools["create_table"]("Route", 2, 2)
    old = [["A", 1.25], ["B", 2]]
    tools["write_table"]("Route", old, ["首", "末"], ["目的地", "耗時"])
    cell = tools["set_table_cell"]("Route", 2, 1, "加工 甲")
    assert cell["row_header"] == "末" and cell["column_header"] == "目的地"
    assert tools["get_table_cell"]("Route", 2, 1)["value"] == "加工 甲"
    assert bridge.history[-1][1]["values"] == old
    assert tools["get_table"]("Route")["values"] == [["A", 1.25], ["加工 甲", 2]]
    assert tools["write_table"]("Route", old)["row_headers"] == ["首", "末"]


def test_bad_dimensions_and_scalars_do_not_mutate(api):
    tools, bridge = api
    tools["create_table"]("T", 1, 2)
    for row, col, value in (
        (0, 1, 5),
        (1, 3, 2),
        (1, 1, True),
        (1, 1, float("nan")),
        (1, 1, float("inf")),
        (1, 1, 2**55),
        (1, 1, "a\x00b"),
    ):
        with pytest.raises(ValueError):
            tools["set_table_cell"]("T", row, col, value)
    for values in ([[1]], [[1, 2], [3]], []):
        with pytest.raises(ValueError):
            tools["write_table"]("T", values)
    with pytest.raises(ValueError):
        tools["write_table"]("T", [[1, 2]], column_headers=["One"])
    bridge.tables["T"]["values"] = [[None, 1]]
    with pytest.raises(BridgeError) as raised:
        tools["write_table"]("T", [[2, 3]])
    assert raised.value.code == "unsupported_table_data"
    assert bridge.writes == 0


def test_write_must_be_read_back_and_never_retried(api):
    tools, bridge = api
    tools["create_table"]("T", 1, 1)
    bridge.ignore_write = True
    with pytest.raises(BridgeError) as raised:
        tools["set_table_cell"]("T", 1, 1, 20)
    assert raised.value.code == "verification_failed"
    assert raised.value.details["history"] == "snapshot-2"
    assert bridge.writes == 1


def test_csv_round_trip_without_formula_execution(api):
    tools, _ = api
    values = [
        ["003", "12", "-23", -4.2],
        ["=1+1", " @X", "\t+5", "＝SUM(A1)"],
        ["""中文,"站"\nA""", "'A", "1e3", 1.5],
    ]
    rows, cols = ["=x", "100", "末"], ["項目", "+b", "@C", "長度"]
    for name in ("T", "U"):
        tools["create_table"](name, 3, 4)
    tools["write_table"]("T", values, rows, cols)
    result = tools["export_csv"]("T", "測試 檔.csv")
    path = Path(result["path"])
    assert path.parent == tables.ROOT / "logs" / "exchange"
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        raw = list(csv.reader(stream))
    assert raw[0] == ["", "項目", "'+b", "'@C", "長度"]
    assert raw[1][0] == "'=x"
    assert all(v.startswith("'") for v in raw[2][1:])
    with pytest.raises(FileExistsError):
        tools["export_csv"]("T", result["filename"])
    restored = tools["import_csv"]("U", result["filename"])
    assert restored["values"] == values
    assert restored["row_headers"] == rows and restored["column_headers"] == cols


def test_csv_reject_invalid_files_and_paths(api):
    tools, bridge = api
    tools["create_table"]("T", 1, 1)
    for invalid in (
        "../outside.csv",
        r"..\foo.csv",
        "C:foo.csv",
        "CON.csv",
        ".csv",
        "x.csv:more.csv",
        "x.txt",
    ):
        with pytest.raises(ValueError):
            tools["import_csv"]("T", invalid)
        with pytest.raises(ValueError):
            tools["export_csv"]("T", invalid)
    file = Path(tools["export_csv"]("T")["path"])
    for bad in ("a,b\nc,d", ",A\nB", ",A\nB,=cmd", ",=X\nY,z", ",A\nB,1e999", ",A\nB," + "a" * 131072):
        file.write_text(bad, encoding="utf-8")
        with pytest.raises(ValueError):
            tools["import_csv"]("T", file.name)
    assert bridge.writes == 0


def test_csv_reject_hard_link(tmp_path, monkeypatch):
    # Windows sandbox forbids creating hard links. Verify the st_nlink guard directly.
    metadata = SimpleNamespace(st_mode=0o100644, st_nlink=2, st_size=12)
    monkeypatch.setattr(Path, "lstat", lambda self: metadata)
    with pytest.raises(ValueError, match="unlinked"):
        tables._parse_csv(tmp_path / "linked.csv", 1, 1)
