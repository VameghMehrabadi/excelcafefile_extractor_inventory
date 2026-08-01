"""Dispatcher that selects the right extractor for an uploaded file."""
from __future__ import annotations

from typing import List

from app.extractors.base import BaseExtractor, ExtractionResult
from app.extractors.inventory import InventoryExtractor
from app.extractors.recipe import RecipeExtractor
from app.utils.persian import normalize_text


def detect_report_type(rows: List[List]) -> str:
    """Inspect the first rows to decide which extractor to use."""
    sample = rows[:12]
    joined = " ".join(
        normalize_text(c) for row in sample for c in row
    )
    if "اجزاء" in joined and "تشکیل" in joined:
        return "recipe_bom"
    if "مرور" in joined and "انبار" in joined:
        return "inventory_review"
    # Fallback heuristics on column headers.
    if "نام محصول" in joined or "عنوان فرمول" in joined:
        return "recipe_bom"
    if "مانده اصلی" in joined or "وارده اصلی" in joined:
        return "inventory_review"
    return "unknown"


_EXTRACTORS = {
    "inventory_review": InventoryExtractor(),
    "recipe_bom": RecipeExtractor(),
}


def extract(rows: List[List], report_type: str | None = None) -> ExtractionResult:
    if report_type is None:
        report_type = detect_report_type(rows)
    extractor = _EXTRACTORS.get(report_type)
    if extractor is None:
        result = ExtractionResult(report_type="unknown")
        result.warnings.append(
            "نوع گزارش شناسایی نشد. می‌توانید نوع را به‌صورت دستی ارسال کنید."
        )
        return result
    return extractor.extract(rows)
