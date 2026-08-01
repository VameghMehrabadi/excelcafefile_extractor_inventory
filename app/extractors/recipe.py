"""Extractor for the 'اجزاء تشکیل دهنده کالا' (Recipe / Bill of Materials) report.

The report is hierarchical: each final product has a header row (name, code,
total cost) followed by several ingredient/component rows, and ends with
summary rows ('جمع فرمول', 'جمع محصول'). Component columns are identified by
their Persian headers once and reused for every block.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from app.extractors.base import BaseExtractor, ExtractionResult
from app.utils.persian import normalize_number, normalize_text

# Ordered header rules for component columns.
_COMP_HEADER_RULES = [
    ("code", lambda h: "کد" in h and "کالا" in h),
    ("name", lambda h: "عنوان" in h and "فرمول" in h),
    ("unit", lambda h: "واحد" in h),
    ("standard_qty", lambda h: "استاندارد" in h),
    ("product_coefficient", lambda h: "ضریب" in h),
    ("waste_percent", lambda h: "درصد" in h),
    ("waste_qty", lambda h: "ضایعات" in h and "مقدار" in h),
    ("net_qty", lambda h: "خالص" in h),
]

_COMP_NUMERIC_FIELDS = {
    "standard_qty",
    "product_coefficient",
    "waste_percent",
    "waste_qty",
    "net_qty",
}

_COMP_LABELS = {
    "code": "کد کالا",
    "name": "عنوان فرمول",
    "unit": "واحد",
    "standard_qty": "مقدار استاندارد",
    "product_coefficient": "ضریب محصول",
    "waste_percent": "درصد ضایعات",
    "waste_qty": "مقدار ضایعات",
    "net_qty": "مقدار خالص",
}

_PRODUCT_LABELS = {
    "name": "نام محصول",
    "code": "کد محصول",
    "total_cost": "قیمت تمام شده",
}

_SUMMARY_MARKERS = ("جمع فرمول", "جمع محصول")


def _classify_component_header(text: str) -> Optional[str]:
    for field, predicate in _COMP_HEADER_RULES:
        if predicate(text):
            return field
    return None


def _find_component_header_row(
    rows: List[List],
) -> Tuple[Optional[int], Dict[int, str]]:
    for idx, row in enumerate(rows):
        normalized = [normalize_text(c) for c in row]
        matched: Dict[int, str] = {}
        for col_idx, cell in enumerate(normalized):
            if not cell:
                continue
            field = _classify_component_header(cell)
            if field:
                matched[col_idx] = field
        if {"code", "name"}.issubset(set(matched.values())):
            return idx, matched
    return None, {}


def _find_label_value(row: List, label: str) -> Optional[str]:
    """Find a cell whose normalized text contains ``label`` and return the
    next non-empty cell's normalized text as the value."""
    normalized = [normalize_text(c) for c in row]
    for i, cell in enumerate(normalized):
        if label in cell:
            # Look forward for the value cell.
            for j in range(i + 1, len(row)):
                val = normalize_text(row[j])
                if val:
                    return val
            return None
    return None


def _is_summary_row(row: List) -> bool:
    joined = " ".join(normalize_text(c) for c in row)
    return any(marker in joined for marker in _SUMMARY_MARKERS)


def _row_has_product_header(row: List) -> bool:
    joined = " ".join(normalize_text(c) for c in row)
    return "نام محصول" in joined


def _extract_product_header(row: List) -> Dict[str, object]:
    product: Dict[str, object] = {}
    for field, label in _PRODUCT_LABELS.items():
        value = _find_label_value(row, label)
        if value is None:
            continue
        if field == "code":
            product[field] = value  # keep as string to preserve leading zeros
        elif field == "total_cost":
            product[field] = normalize_number(value)
        else:
            product[field] = value
    return product


class RecipeExtractor(BaseExtractor):
    report_type = "recipe_bom"

    def extract(self, rows: List[List]) -> ExtractionResult:
        result = ExtractionResult(report_type=self.report_type)

        header_idx, col_map = _find_component_header_row(rows)
        if header_idx is None:
            result.warnings.append("هدر ستون‌های اجزاء تشکیل‌دهنده پیدا نشد.")
            result.markdown = "_هدر ستون‌ها پیدا نشد._"
            return result

        products: List[Dict[str, object]] = []
        current: Optional[Dict[str, object]] = None

        for raw_row in rows[header_idx + 1:]:
            # Use raw column indices (do NOT strip leading/trailing empties —
            # that would shift columns away from the header's indices).
            row = list(raw_row)
            if not any(c not in (None, "") for c in row):
                continue

            # A new product block starts.
            if _row_has_product_header(row):
                if current is not None:
                    products.append(current)
                current = _extract_product_header(row)
                current.setdefault("components", [])
                continue

            if current is None:
                # Component rows before any product header — ignore.
                continue

            if _is_summary_row(row):
                # Optionally capture the formula/product total.
                continue

            # Otherwise treat as a component row using the column map.
            component: Dict[str, object] = {}
            for col_idx, field in col_map.items():
                if col_idx >= len(row):
                    continue
                value = row[col_idx]
                if field == "code":
                    component[field] = normalize_text(value)
                elif field in ("name", "unit"):
                    component[field] = normalize_text(value)
                elif field in _COMP_NUMERIC_FIELDS:
                    component[field] = normalize_number(value)
                else:
                    component[field] = normalize_text(value)

            # Require at least a code or a name to be a real component.
            if not (component.get("code") or component.get("name")):
                continue
            # Skip rows that are clearly leftover headers.
            if component.get("code") and not re.search(r"[\d۰-۹٠-٩]", str(component["code"])):
                continue

            current.setdefault("components", []).append(component)

        if current is not None:
            products.append(current)

        # Drop products that ended up with no components and no code/name.
        result.records = [
            p for p in products if p.get("code") or p.get("name") or p.get("components")
        ]
        result.markdown = _to_markdown(result.records)
        return result


def _to_markdown(products: List[Dict[str, object]]) -> str:
    if not products:
        return "_هیچ محصولی استخراج نشد._"
    comp_fields = ["code", "name", "unit", "standard_qty", "product_coefficient",
                   "waste_percent", "waste_qty", "net_qty"]
    lines: List[str] = []
    for product in products:
        name = product.get("name") or "—"
        code = product.get("code") or "—"
        cost = product.get("total_cost")
        cost_str = "" if cost is None else f" | قیمت تمام شده: {cost}"
        lines.append(f"## محصول: {name} (کد: {code}{cost_str})")
        components = product.get("components", [])
        if not components:
            lines.append("_بدون جزء._\n")
            continue
        header = "| " + " | ".join(_COMP_LABELS[f] for f in comp_fields) + " |"
        sep = "| " + " | ".join("---" for _ in comp_fields) + " |"
        lines.append(header)
        lines.append(sep)
        for comp in components:
            cells = []
            for f in comp_fields:
                v = comp.get(f)
                cells.append("" if v is None else str(v))
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")
    return "\n".join(lines)
