"""Smoke tests that build sample workbooks matching the described cafe reports
and verify the extractors produce the expected structured output.

Run with:  python -m tests.test_extractors
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

# Make `app` importable when running from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openpyxl import Workbook

from app.extractors.dispatcher import extract
from app.utils.file_utils import read_rows


def build_inventory_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.sheet_view.rightToLeft = True
    # Rows 1-4: metadata
    ws.append(["مرور انبار", None, None, None, "پلتفرم پج"])
    ws.append(["تاریخ گزارش: 1405/02/17"])
    ws.append(["از تاریخ: 1405/02/01", None, None, None, None, None, "تا تاریخ: 1405/02/31"])
    ws.append(["صفحه: 1"])
    # Row 5: headers (RTL physical order is reversed, but openpyxl stores
    # left-to-right; we just place them in the order the header text appears
    # visually from right to left. The extractor maps by text, not position.)
    ws.append([
        "کد", "عنوان", "واحد سنجش", "مانده اصلی ابتدا", "وارده اصلی",
        "صادره اصلی", "مانده اصلی", "وارده ریالی", "صادره ریالی", "مانده ریالی",
    ])
    # Row 6+: data
    ws.append(["0101", "پنیر لیقوان", "گرم", 3300, 0, 2519, 781, 0, 343585, 107601])
    ws.append(["0102", "پنیر خامه ای", "گرم", 29845.5, 25245.5, 4600, 4937.155, 0, 0, "536,251-"])
    ws.append(["", "", "", "", "", "", "", "", "", ""])  # blank row to be skipped
    ws.append(["0103", "کره حیوانی", "گرم", 2000, 1000, 500, 2500, 2430000, 1215000, 3037500])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_recipe_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.sheet_view.rightToLeft = True
    # Top metadata
    ws.append(["پلتفرم پنج", None, None, "اجزاء تشکیل دهنده کالا"])
    ws.append(["05/03/17"])
    # Component column headers
    ws.append([
        "کد کالا", "عنوان فرمول", "واحد سنجش", "مقدار استاندارد",
        "ضریب محصول", "درصد ضایعات", "مقدار ضایعات", "مقدار خالص",
    ])
    # Block 1: product header
    ws.append(["نام محصول:", "چای تک نفره", "کد محصول:", "17001", "قیمت تمام شده:", 73030])
    ws.append(["1305", "چای سیاه", "گرم", 1.000, 1, 0, 0, 1.0])
    ws.append(["0618", "چوب دارچین", "گرم", 0.500, 1, 0, 0, 0.5])
    ws.append(["0624", "نبات بسته بندی", "عدد", 15.000, 1, 0, 0, 15])
    ws.append(["جمع فرمول", "", "", "", "", "", "", ""])
    ws.append(["جمع محصول", "", "", "", "", "", "", ""])
    # Block 2
    ws.append(["نام محصول:", "چای دو نفره", "کد محصول:", "17002", "قیمت تمام شده:", 219362])
    ws.append(["1305", "چای سیاه", "گرم", 3.000, 1, 0, 0, 3.0])
    ws.append(["0618", "چوب دارچین", "گرم", 1.000, 1, 0, 0, 1.0])
    ws.append(["0619", "گل محمدی", "گرم", 1.000, 1, 0, 0, 1.0])
    ws.append(["0624", "نبات بسته بندی", "عدد", 80.000, 1, 0, 0, 80])
    ws.append(["جمع فرمول", "", "", "", "", "", "", ""])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_inventory():
    rows = read_rows(build_inventory_bytes(), "inventory.xlsx")
    result = extract(rows)
    assert result.report_type == "inventory_review", result.report_type
    assert len(result.records) == 3, f"expected 3 records, got {len(result.records)}"
    r0 = result.records[0]
    assert r0["code"] == "0101", r0
    assert r0["title"] == "پنیر لیقوان", r0
    assert r0["final_balance_qty"] == 781, r0
    # Trailing-minus negative number must parse to a negative float.
    r1 = result.records[1]
    assert r1["final_balance_rial"] == -536251.0, r1
    assert result.meta.get("report_date") == "1405/02/17", result.meta
    print("OK inventory:", len(result.records), "records")
    print(result.markdown[:200], "...")


def test_recipe():
    rows = read_rows(build_recipe_bytes(), "recipe.xlsx")
    result = extract(rows)
    assert result.report_type == "recipe_bom", result.report_type
    assert len(result.records) == 2, f"expected 2 products, got {len(result.records)}"
    p0 = result.records[0]
    assert p0["name"] == "چای تک نفره", p0
    assert p0["code"] == "17001", p0
    assert p0["total_cost"] == 73030, p0
    comps = p0["components"]
    assert len(comps) == 3, comps
    assert comps[0]["code"] == "1305", comps[0]
    assert comps[0]["name"] == "چای سیاه", comps[0]
    assert comps[0]["standard_qty"] == 1.0, comps[0]
    p1 = result.records[1]
    assert p1["name"] == "چای دو نفره", p1
    assert len(p1["components"]) == 4, p1
    print("OK recipe:", len(result.records), "products")
    print(result.markdown[:200], "...")


if __name__ == "__main__":
    test_inventory()
    test_recipe()
    print("\nAll extractor smoke tests passed.")
