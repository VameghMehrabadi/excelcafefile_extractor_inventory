"""Extractor for the 'مرور انبار' (Inventory Review) report.

The report is a flat, right-to-left table. Column order in the physical sheet
is unreliable because of RTL layout and decorative empty columns, so columns
are mapped by their Persian header text rather than by position.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from app.extractors.base import BaseExtractor, ExtractionResult
from app.utils.persian import normalize_number, normalize_text, parse_number

# Ordered rules: (field_name, predicate on normalized header text).
# More specific rules must come first (e.g. "ریالی" before plain "وارده").
# Predicates are kept tolerant to cover common synonym variations used by
# different Persian accounting suites.
_HEADER_RULES = [
    ("inward_rial", lambda h: "ریال" in h and ("وارده" in h or "ورود" in h or "ورودی" in h)),
    ("outward_rial", lambda h: "ریال" in h and ("صادره" in h or "خروج" in h or "خروجی" in h)),
    ("final_balance_rial", lambda h: "ریال" in h and ("مانده" in h or "موجودی" in h)),
    ("initial_balance", lambda h: "ابتدا" in h or "ابتدای" in h or "اولیه" in h
     or ("اول" in h and "دوره" in h)),
    ("inward_qty", lambda h: ("وارده" in h or "ورود" in h or "ورودی" in h) and "ریال" not in h),
    ("outward_qty", lambda h: ("صادره" in h or "خروج" in h or "خروجی" in h) and "ریال" not in h),
    ("final_balance_qty", lambda h: ("مانده" in h or "موجودی" in h) and "ریال" not in h),
    ("unit", lambda h: "واحد" in h),
    ("code", lambda h: h == "کد" or h.startswith("کد")),
    ("title", lambda h: "عنوان" in h or "نام" in h),
]

# Persian label for each field, used in the Markdown table header.
_LABELS = {
    "code": "کد",
    "title": "عنوان",
    "unit": "واحد",
    "initial_balance": "مانده ابتدا",
    "inward_qty": "وارده",
    "outward_qty": "صادره",
    "final_balance_qty": "مانده",
    "inward_rial": "وارده ریالی",
    "outward_rial": "صادره ریالی",
    "final_balance_rial": "مانده ریالی",
}

_NUMERIC_FIELDS = {
    "initial_balance",
    "inward_qty",
    "outward_qty",
    "final_balance_qty",
    "inward_rial",
    "outward_rial",
    "final_balance_rial",
}

_META_PATTERNS = {
    "report_name": r"مرور\s*انبار",
    "report_date": r"تاریخ\s*گزارش\s*[:：]?\s*([\d/]+)",
    "from_date": r"از\s*تاریخ\s*[:：]?\s*([\d/]+)",
    "to_date": r"تا\s*تاریخ\s*[:：]?\s*([\d/]+)",
    "page": r"صفحه\s*[:：]?\s*([\d]+)",
}


def _classify_header(header_text: str) -> Optional[str]:
    h = header_text
    for field, predicate in _HEADER_RULES:
        if predicate(h):
            return field
    return None


def _extract_meta(rows: List[List]) -> Dict[str, str]:
    """Scan the top rows for report-level metadata."""
    meta: Dict[str, str] = {}
    scan_limit = min(8, len(rows))
    for row in rows[:scan_limit]:
        joined = " ".join(normalize_text(c) for c in row)
        if not joined:
            continue
        for key, pattern in _META_PATTERNS.items():
            if key in meta:
                continue
            m = re.search(pattern, joined)
            if m:
                meta[key] = m.group(1).strip() if m.groups() else m.group(0).strip()
    return meta


def _find_header_row(rows: List[List]) -> Tuple[Optional[int], Dict[int, str]]:
    """Locate the header row and build a {column_index: field_name} map."""
    for idx, row in enumerate(rows):
        normalized = [normalize_text(c) for c in row]
        matched: Dict[int, str] = {}
        for col_idx, cell in enumerate(normalized):
            if not cell:
                continue
            field = _classify_header(cell)
            if field:
                matched[col_idx] = field
        # Require at least the core identifiers to treat this as the header row.
        if {"code", "title"}.issubset(set(matched.values())):
            return idx, matched
    return None, {}


class InventoryExtractor(BaseExtractor):
    report_type = "inventory_review"

    def extract(self, rows: List[List]) -> ExtractionResult:
        result = ExtractionResult(report_type=self.report_type)
        result.meta = _extract_meta(rows)

        header_idx, col_map = _find_header_row(rows)
        if header_idx is None:
            result.warnings.append("هدر جدول مرور انبار پیدا نشد.")
            result.markdown = "_هدر جدول پیدا نشد._"
            return result

        # Debug info: which row was treated as the header and how columns mapped.
        result.meta["debug_header_row_index"] = header_idx
        result.meta["debug_header_row"] = [
            normalize_text(c) for c in rows[header_idx]
        ]
        result.meta["debug_column_map"] = {
            str(col): field for col, field in col_map.items()
        }

        data_rows = rows[header_idx + 1:]

        for raw_row in data_rows:
            # Use raw column indices (do NOT strip leading/trailing empties —
            # that would shift columns away from the header's indices).
            row = list(raw_row)
            if not any(c not in (None, "") for c in row):
                continue  # fully empty row
            normalized = [normalize_text(c) for c in row]
            # Skip repeated header rows or section dividers.
            if any(_classify_header(c) for c in normalized if c):
                if {"code", "title"}.issubset(
                    {_classify_header(c) for c in normalized if c}
                ):
                    continue

            record: Dict[str, object] = {}
            for col_idx, field in col_map.items():
                if col_idx >= len(row):
                    continue
                value = row[col_idx]
                if field == "code":
                    # Keep codes as strings to preserve leading zeros (e.g. 0101).
                    record[field] = normalize_text(value)
                elif field == "title" or field == "unit":
                    record[field] = normalize_text(value)
                elif field in _NUMERIC_FIELDS:
                    record[field] = normalize_number(value)
                else:
                    record[field] = normalize_text(value)

            # A valid record must have a code or a title.
            if not (record.get("code") or record.get("title")):
                continue
            # Skip summary/total rows that lack a real code.
            code = record.get("code", "")
            if code and not re.search(r"\d", code):
                continue

            result.records.append(record)

        result.markdown = _to_markdown(result.records)
        return result


def _to_markdown(records: List[Dict[str, object]]) -> str:
    if not records:
        return "_هیچ رکوردی استخراج نشد._"
    # Preferred display order; only columns actually present are shown.
    preferred = ["code", "title", "unit", "initial_balance", "inward_qty",
                 "outward_qty", "final_balance_qty", "inward_rial",
                 "outward_rial", "final_balance_rial"]
    present = [f for f in preferred if any(f in r for r in records)]
    header = "| " + " | ".join(_LABELS[f] for f in present) + " |"
    separator = "| " + " | ".join("---" for _ in present) + " |"
    lines = [header, separator]
    for rec in records:
        cells = ["" if rec.get(f) is None else str(rec.get(f)) for f in present]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)
