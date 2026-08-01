"""Persian text and number normalization utilities."""
from __future__ import annotations

import re
from typing import Optional

# Persian digits ۰-۹ (U+06F0..U+06F9) and Arabic-Indic digits ٠-٩ (U+0660..U+0669)
_PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"


def normalize_text(value) -> str:
    """Normalize a cell value into a clean Persian string.

    - Converts None to empty string.
    - Strips surrounding whitespace and ZWNJ artifacts.
    - Converts Arabic Yeh/Kaf to Persian Yeh/Kaf.
    - Collapses internal whitespace.
    """
    if value is None:
        return ""
    text = str(value)
    # Arabic letters -> Persian equivalents
    text = text.replace("ي", "ی").replace("ك", "ک")
    # Remove zero-width non-joiner / zero-width space for matching robustness
    text = text.replace("\u200c", "").replace("\u200d", "").replace("\u200b", "")
    # Collapse whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text


def digits_to_latin(text: str) -> str:
    """Convert Persian/Arabic digits in a string to Latin digits."""
    table = str.maketrans(_PERSIAN_DIGITS + _ARABIC_DIGITS, "0123456789" * 2)
    return text.translate(table)


def parse_number(value) -> Optional[float]:
    """Parse a numeric value that may contain Persian/Arabic digits, thousands
    separators (commas), or a trailing minus sign (common in Persian accounting
    software, e.g. ``536,251-``).

    Returns ``None`` when the value cannot be interpreted as a number.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = digits_to_latin(str(value)).strip()
    if not text:
        return None

    # Detect a trailing minus sign (Persian accounting style).
    trailing_negative = text.endswith("-") or text.endswith("−")
    if trailing_negative:
        text = text[:-1].strip()

    # Remove thousands separators and spaces used as separators.
    text = text.replace(",", "").replace("،", "").replace(" ", "")

    # Handle a leading sign.
    sign = 1.0
    if text.startswith("+"):
        text = text[1:]
    elif text.startswith("-") or text.startswith("−"):
        sign = -1.0
        text = text[1:]

    if not text:
        return None

    try:
        return sign * (-1.0 if trailing_negative else 1.0) * float(text)
    except ValueError:
        return None


def to_int_if_clean(number: Optional[float]) -> Optional[int]:
    """Round a parsed number to int when it has no meaningful fractional part."""
    if number is None:
        return None
    if abs(number - round(number)) < 1e-9:
        return int(round(number))
    return None


def normalize_number(value):
    """Return an int when the value is whole, otherwise a float; ``None`` if not a number."""
    parsed = parse_number(value)
    if parsed is None:
        return None
    whole = to_int_if_clean(parsed)
    return whole if whole is not None else parsed
