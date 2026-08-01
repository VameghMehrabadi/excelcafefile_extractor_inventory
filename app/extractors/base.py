"""Base classes and shared data structures for extractors."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# Preferred key order for clean output (per report type).
_INVENTORY_ORDER = [
    "code", "title", "unit",
    "initial_balance", "inward_qty", "outward_qty", "final_balance_qty",
    "inward_rial", "outward_rial", "final_balance_rial",
]
_RECIPE_PRODUCT_ORDER = ["code", "name", "total_cost", "components"]
_RECIPE_COMPONENT_ORDER = [
    "code", "name", "unit",
    "standard_qty", "product_coefficient", "waste_percent", "waste_qty", "net_qty",
]

_FIELD_ORDER = {
    "inventory_review": _INVENTORY_ORDER,
    "recipe_bom": _RECIPE_PRODUCT_ORDER,
}


def _ordered_record(record: Dict[str, Any], order: List[str]) -> Dict[str, Any]:
    """Return a new dict with keys in ``order`` (then any extras), dropping
    keys whose value is ``None`` or an empty string."""
    cleaned: Dict[str, Any] = {}
    for key in order:
        if key in record:
            value = record[key]
            if value is None or value == "":
                continue
            cleaned[key] = value
    for key, value in record.items():
        if key in cleaned or key in order:
            continue
        if value is None or value == "":
            continue
        cleaned[key] = value
    return cleaned


@dataclass
class ExtractionResult:
    """The structured output produced by an extractor.

    ``meta`` holds report-level metadata (title, dates, page, ...).
    ``records`` is a list of flat dictionaries, one per logical row.
    ``markdown`` is a ready-to-paste Markdown rendering for LLM context.
    """

    report_type: str
    meta: Dict[str, Any] = field(default_factory=dict)
    records: List[Dict[str, Any]] = field(default_factory=list)
    markdown: str = ""
    warnings: List[str] = field(default_factory=list)

    def to_clean_dict(self, include_debug: bool = False) -> Dict[str, Any]:
        """Produce a maximally clean payload for an LLM / API response.

        - Debug fields (``debug_*``) are stripped from ``meta`` unless
          ``include_debug`` is True.
        - Each record is re-ordered into a sensible key order and stripped
          of ``None`` / empty-string values.
        - ``warnings`` is omitted when empty.
        """
        meta = self.meta or {}
        clean_meta = {k: v for k, v in meta.items() if not k.startswith("debug_")}
        debug_meta = {k: v for k, v in meta.items() if k.startswith("debug_")}

        order = _FIELD_ORDER.get(self.report_type, [])
        if self.report_type == "recipe_bom":
            clean_records = []
            for product in self.records:
                p = _ordered_record(product, _RECIPE_PRODUCT_ORDER)
                comps = p.get("components")
                if isinstance(comps, list):
                    p["components"] = [
                        _ordered_record(c, _RECIPE_COMPONENT_ORDER) for c in comps
                    ]
                clean_records.append(p)
        else:
            clean_records = [_ordered_record(r, order) for r in self.records]

        payload: Dict[str, Any] = {
            "report_type": self.report_type,
            "meta": clean_meta,
            "count": len(clean_records),
            "records": clean_records,
            "markdown": self.markdown,
        }
        if self.warnings:
            payload["warnings"] = self.warnings
        if include_debug and debug_meta:
            payload["debug"] = debug_meta
        return payload

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_type": self.report_type,
            "meta": self.meta,
            "records": self.records,
            "markdown": self.markdown,
            "warnings": self.warnings,
        }


class BaseExtractor:
    """Subclasses implement :meth:`extract` and return an :class:`ExtractionResult`."""

    report_type: str = "unknown"

    def extract(self, rows: List[List]) -> ExtractionResult:  # pragma: no cover
        raise NotImplementedError
