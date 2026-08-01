"""Helpers for reading uploaded files into a uniform row iterator.

Supports:
  * ``.xlsx`` / ``.xlsm`` via openpyxl
  * ``.xls`` (real OLE2 binary) via xlrd
  * ``.xls`` / ``.html`` that are actually HTML tables (very common with
    Persian accounting software exports) via pandas.read_html
  * ``.csv`` / ``.txt`` with Persian-friendly encoding detection
"""
from __future__ import annotations

import csv
import io
from typing import List

# OLE2 compound document magic bytes (real .xls files start with this).
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0"
_ZIP_MAGIC = b"PK\x03\x04"


def read_rows(content: bytes, filename: str) -> List[List]:
    """Read an uploaded file into a list of rows (each a list of cell values,
    left-to-right physical column order)."""
    name = (filename or "").lower()
    stripped = content.lstrip()

    # 1) HTML disguised as .xls (or real .html/.htm).
    if stripped[:1] in (b"<",) or name.endswith((".html", ".htm")):
        try:
            return _read_html(content)
        except Exception:
            # Fall through to other strategies if HTML parsing fails.
            pass

    # 2) Real .xlsx (zip) -> openpyxl.
    if content[:4] == _ZIP_MAGIC or name.endswith((".xlsx", ".xlsm")):
        return _read_xlsx(content)

    # 3) Real .xls (OLE2) -> xlrd.
    if content[:4] == _OLE2_MAGIC or name.endswith(".xls"):
        try:
            return _read_xls(content)
        except Exception:
            # Some exporters name HTML files ".xls"; try HTML as a fallback.
            return _read_html(content)

    # 4) CSV / text.
    if name.endswith((".csv", ".txt")) or _looks_like_csv(content):
        return _read_csv(content)

    # 5) Last resort: try HTML then xlsx.
    try:
        return _read_html(content)
    except Exception:
        return _read_xlsx(content)


def _looks_like_csv(content: bytes) -> bool:
    head = content[:512]
    try:
        text = head.decode("utf-8", errors="ignore")
    except Exception:
        return False
    return "," in text or "\t" in text


def _read_xlsx(content: bytes) -> List[List]:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    rows: List[List] = []
    for sheet in wb.worksheets:
        for row in sheet.iter_rows(values_only=True):
            rows.append(list(row))
        break  # first worksheet only
    wb.close()
    return rows


def _read_xls(content: bytes) -> List[List]:
    import xlrd

    book = xlrd.open_workbook(file_contents=content)
    sheet = book.sheet_by_index(0)
    rows: List[List] = []
    for r in range(sheet.nrows):
        rows.append([_xlrd_cell(sheet.cell_value(r, c)) for c in range(sheet.ncols)])
    book.release_resources()
    return rows


def _xlrd_cell(value):
    # xlrd returns floats for numbers that are really ints; keep ints clean.
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _read_html(content: bytes) -> List[List]:
    """Parse the first <table> in an HTML document into rows."""
    import pandas as pd

    tables = pd.read_html(io.BytesIO(content))
    if not tables:
        return []
    df = tables[0]
    rows: List[List] = []
    for _, record in df.iterrows():
        rows.append([_clean_cell(v) for v in record.tolist()])
    return rows


def _clean_cell(value):
    if value is None:
        return None
    # pandas often returns NaN for empty cells.
    try:
        import math
        if isinstance(value, float) and math.isnan(value):
            return None
    except Exception:
        pass
    return value


def _read_csv(content: bytes) -> List[List]:
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1256", "utf-16"):
        try:
            text = content.decode(encoding)
            # Normalize possible tab-separated exports.
            sample = text[:4096]
            delimiter = "\t" if sample.count("\t") > sample.count(",") else ","
            reader = csv.reader(io.StringIO(text), delimiter=delimiter)
            return [list(row) for row in reader]
        except (UnicodeDecodeError, csv.Error) as exc:
            last_error = exc
            continue
    raise ValueError(f"Could not decode CSV file: {last_error}")
