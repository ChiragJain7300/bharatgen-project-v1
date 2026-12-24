"""Deterministic normalization for Indian currency, quantities, dates, and SKUs."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

_CURRENCY_PREFIX_RE = re.compile(r"(?:₹|rs\.?|inr)\s*", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_ABSTENTION_TOKENS = {"", "null", "none", "n/a", "na", "[unclear]", "unclear", "-", "—"}

_DATE_FORMATS = (
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%Y-%m-%d",
    "%d/%m/%y",
    "%d-%m-%y",
)


def parse_decimal(value: str | int | float | Decimal | None) -> Decimal | None:
    """Parse Indian-formatted currency/number strings (e.g. '₹1,25,000.50') into Decimal.

    Returns None on missing values, abstention markers, or unparseable input.
    Note: float inputs are converted via str(value) to avoid binary artifacts.
    """
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    if isinstance(value, float):
        return parse_decimal(str(value))

    raw = str(value).strip()
    if raw.lower() in _ABSTENTION_TOKENS:
        return None

    cleaned = _CURRENCY_PREFIX_RE.sub("", raw)
    cleaned = cleaned.replace("/-", "").replace("%", "").strip()
    cleaned = _WHITESPACE_RE.sub("", cleaned)
    cleaned = cleaned.replace(",", "")

    # Handle parentheses negative format: (1250.00) -> -1250.00
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]

    if not cleaned:
        return None

    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return None
    return dec if dec.is_finite() else None


def parse_date(value: str | date | datetime | None) -> date | None:
    """Parse DD/MM/YYYY, DD-MM-YYYY, or ISO YYYY-MM-DD dates into datetime.date."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    raw = str(value).strip()
    if raw.lower() in _ABSTENTION_TOKENS:
        return None

    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def normalize_token(value: str | None) -> str | None:
    """Uppercase, strip, and collapse internal whitespace for IDs/SKUs/PO refs."""
    if value is None:
        return None
    raw = str(value).strip()
    if raw.lower() in _ABSTENTION_TOKENS:
        return None
    return _WHITESPACE_RE.sub(" ", raw).upper()
