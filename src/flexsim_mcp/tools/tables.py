"""Bounded Global Table operations. CSV files stay under the project exchange directory."""

import csv
import io
import math
import os
import re
import stat
import unicodedata
from pathlib import PureWindowsPath
from typing import Annotated
from uuid import uuid4

from pydantic import Field

from ..client import verify
from ..config import ROOT
from ..protocol import BridgeError
from ..validation import Name, Number, check_name

Row = Annotated[int, Field(strict=True, ge=1, le=100)]
Col = Annotated[int, Field(strict=True, ge=1, le=50)]
Text = Annotated[str, Field(max_length=2048)]
Scalar = Annotated[int, Field(strict=True)] | Number | Text
Values = Annotated[
    list[Annotated[list[Scalar], Field(min_length=1, max_length=50)]],
    Field(min_length=1, max_length=100),
]
_NUMERIC = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?")
_CSV_LIMIT = 128 * 1024


def _size(rows, cols):
    if not (
        type(rows) is int
        and type(cols) is int
        and 1 <= rows <= 100
        and 1 <= cols <= 50
        and rows * cols <= 400
    ):
        raise ValueError("Global Table requires 1..100 rows, 1..50 columns and at most 400 cells.")


def _text(value):
    if not isinstance(value, str) or "\x00" in value or len(value) > 2048:
        raise ValueError("Expected text of at most 2048 characters without NUL.")
    value.encode("utf-8")
    return value


def _scalar(value):
    if isinstance(value, str):
        return _text(value)
    if type(value) is int and abs(value) > 2**53 - 1:
        raise ValueError("Use text for integer identifiers beyond the exact double range.")
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Only finite numbers or text are writable.")
    return value


def _check(table, *, reading=False):
    rows, cols = table["rows"], table["cols"]
    _size(rows, cols)
    if table.get("unsupported"):
        raise BridgeError("unsupported_table_data")
    for key, length in (("row_headers", rows), ("column_headers", cols)):
        headers = table[key]
        if not isinstance(headers, list) or len(headers) != length:
            raise ValueError(f"Expected {length} entries for {key}.")
        for header in headers:
            _text(header)
    values = table["values"]
    if (
        not isinstance(values, list)
        or len(values) != rows
        or any(not isinstance(row, list) or len(row) != cols for row in values)
    ):
        raise ValueError(f"Expected a rectangular {rows} × {cols} matrix. Resizing is not supported.")
    for row in values:
        for value in row:
            if value is not None or not reading:
                _scalar(value)


def _cell(table, row, col):
    if not (1 <= row <= table["rows"] and 1 <= col <= table["cols"]):
        raise ValueError("Cell index outside the current table. Row and column start at 1.")
    return {
        "name": table["name"],
        "row": row,
        "col": col,
        "value": table["values"][row - 1][col - 1],
        "row_header": table["row_headers"][row - 1],
        "column_header": table["column_headers"][col - 1],
    }


def _file(filename):
    check_name(filename)
    reserved = getattr(os.path, "isreserved", None)
    if (
        not filename.lower().endswith(".csv")
        or not filename[:-4].strip()
        or (reserved(filename) if reserved else PureWindowsPath(filename).is_reserved())
    ):
        raise ValueError("Expected a plain, non-reserved .csv filename.")
    directory = ROOT / "logs" / "exchange"
    if directory.resolve() != directory:
        raise ValueError("Redirected exchange directory.")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / filename
    if path.resolve() != path or path.is_symlink() or path.is_junction():
        raise ValueError("Links are not allowed in the exchange directory.")
    return path


def _formula(text):
    # Reject hidden prefixes and full-width variants recognized by spreadsheet programs.
    start = unicodedata.normalize("NFKC", text).lstrip(" \t\r\n\v\f\ufeff")
    return start.startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n"))


def _encode(value):
    if value is None:
        raise BridgeError("unsupported_table_data", "Cannot export ambiguous null cells.")
    if isinstance(value, str) and (
        value.startswith("'") or _formula(value) or _NUMERIC.fullmatch(value)
    ):
        return "'" + value
    return value


def _decode(text, *, header=False):
    if text.startswith("'"):
        return _text(text[1:])
    if not header and _NUMERIC.fullmatch(text):
        number = float(text) if any(c in text for c in "eE.") else int(text)
        return _scalar(number)
    if _formula(text):
        raise ValueError("CSV formula-like text must be escaped with a leading apostrophe.")
    return _text(text)


def _parse_csv(path, rows, cols):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > _CSV_LIMIT:
        raise ValueError("Expected a regular, unlinked CSV file of at most 128 KiB.")
    with path.open("rb") as source:
        payload = source.read(_CSV_LIMIT + 1)
    if len(payload) > _CSV_LIMIT:
        raise ValueError("CSV exceeds 128 KiB.")
    try:
        records = list(csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True))
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV: {exc}") from exc
    if len(records) != rows + 1 or any(len(row) != cols + 1 for row in records) or records[0][0] != "":
        raise ValueError(
            "CSV requires an empty top-left cell, header row, row labels and matching size."
        )
    return {
        "column_headers": [_decode(v, header=True) for v in records[0][1:]],
        "row_headers": [_decode(r[0], header=True) for r in records[1:]],
        "values": [[_decode(v) for v in r[1:]] for r in records[1:]],
    }


def register(tool, client):
    def read(name):
        table = client.request("read_table", name=check_name(name))
        verify(table.get("name") == name)
        _check(table, reading=True)
        return table

    def write(previous, values, row_headers=None, column_headers=None):
        data = {
            "name": previous["name"],
            "values": values,
            "row_headers": previous["row_headers"] if row_headers is None else row_headers,
            "column_headers": previous["column_headers"] if column_headers is None else column_headers,
        }
        _check(previous | data)
        if any(value is None for row in previous["values"] for value in row):
            raise BridgeError("unsupported_table_data", "Refusing to overwrite ambiguous null cells.")
        history = client.before("write_table", previous)
        prior = [previous["values"], previous["row_headers"], previous["column_headers"]]
        client.request("write_table", prior=prior, **data)
        actual = read(previous["name"])
        verify(all(actual[k] == v for k, v in data.items()), history=history)
        return actual | {"history": history}

    @tool
    def flexsim_list_tables() -> dict:
        """List the model's Global Tables."""
        return client.request("tables")

    @tool
    def flexsim_create_table(name: Name, rows: Row, cols: Col) -> dict:
        """Create a new Global Table with at most 400 cells. Never replace an existing table."""
        check_name(name)
        _size(rows, cols)
        listing = client.request("tables")
        if any(item.casefold() == name.casefold() for item in listing["tables"]):
            raise BridgeError("duplicate_table")
        history = client.before("create_table", {"name": name, "tables": listing["tables"]})
        client.request("create_table", name=name, rows=rows, cols=cols)
        actual = read(name)
        verify((actual["rows"], actual["cols"]) == (rows, cols), history=history)
        return actual | {"history": history}

    @tool
    def flexsim_get_table(name: Name) -> dict:
        """Read all values and headers of a Global Table with at most 400 cells."""
        return read(name)

    @tool
    def flexsim_get_table_cell(name: Name, row: Row, col: Col) -> dict:
        """Read a single cell and both headers. Row and column are one-based."""
        return _cell(read(name), row, col)

    @tool
    def flexsim_set_table_cell(name: Name, row: Row, col: Col, value: Scalar) -> dict:
        """Update one scalar cell by one-based indices. Verify the rest of the table was preserved."""
        previous = read(name)
        _cell(previous, row, col)
        values = [r.copy() for r in previous["values"]]
        values[row - 1][col - 1] = value
        actual = write(previous, values)
        return _cell(actual, row, col) | {"history": actual["history"]}

    @tool
    def flexsim_write_table(
        name: Name,
        values: Values,
        row_headers: list[Text] | None = None,
        column_headers: list[Text] | None = None,
    ) -> dict:
        """Replace a same-sized rectangular number/text matrix. Omitted headers stay unchanged."""
        return write(read(name), values, row_headers, column_headers)

    @tool
    def flexsim_import_csv(name: Name, filename: Name) -> dict:
        """Import UTF-8 from project logs/exchange into an existing same-sized table. Blank corner, top and left headers."""
        path = _file(filename)
        previous = read(name)
        data = _parse_csv(path, previous["rows"], previous["cols"])
        return write(previous, **data) | {"filename": filename}

    @tool
    def flexsim_export_csv(name: Name, filename: Name | None = None) -> dict:
        """Create a new UTF-8 CSV in logs/exchange. Escape formula-like and numeric text with an apostrophe."""
        path = _file(filename if filename is not None else f"table-{uuid4().hex}.csv")
        table = read(name)
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer, quoting=csv.QUOTE_ALL)
        writer.writerow(["", *map(_encode, table["column_headers"])])
        for label, row in zip(table["row_headers"], table["values"]):
            writer.writerow([_encode(label), *map(_encode, row)])
        payload = buffer.getvalue().encode("utf-8-sig")
        if len(payload) > _CSV_LIMIT:
            raise ValueError("CSV exceeds 128 KiB.")
        with path.open("xb") as stream:
            stream.write(payload)
        return {
            "name": name,
            "filename": path.name,
            "path": str(path),
            "rows": table["rows"],
            "cols": table["cols"],
        }
