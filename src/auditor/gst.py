"""GSTIN regex, Luhn mod-36 checksum, state-code check, and date-aware GST slab checks."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Any

from auditor.normalize import parse_date, parse_decimal

GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def normalize_gstin(value: str | None) -> str:
    if value is None:
        return ""
    return value.strip().replace(" ", "").replace("-", "").upper()


def gstin_check_char(first14: str) -> str:
    """Compute the 15th check character for a 14-char GSTIN prefix using Luhn mod-36."""
    if len(first14) != 14:
        raise ValueError(f"Expected 14 characters for GSTIN prefix, got {len(first14)}")
    total = 0
    for i, ch in enumerate(first14):
        factor = 1 if i % 2 == 0 else 2
        p = CHARS.index(ch) * factor
        total += (p // 36) + (p % 36)
    return CHARS[(36 - (total % 36)) % 36]


def is_valid_gstin(value: str | None, valid_state_codes: set[str] | None = None) -> bool:
    """Return True iff format, optional state code, and mod-36 checksum are all valid."""
    code = normalize_gstin(value)
    if not GSTIN_RE.match(code):
        return False
    if valid_state_codes is not None and code[:2] not in valid_state_codes:
        return False
    return code[-1] == gstin_check_char(code[:14])


def make_valid_gstin(first14: str) -> str:
    """Helper for tests & synthetic data generation: appends the valid check char."""
    prefix = normalize_gstin(first14)
    if len(prefix) != 14:
        raise ValueError(f"Expected 14-char prefix, got {len(prefix)}")
    return prefix + gstin_check_char(prefix)


def gstin_state_code(value: str | None) -> str | None:
    code = normalize_gstin(value)
    if len(code) >= 2 and code[:2].isdigit():
        return code[:2]
    return None


def allowed_gst_slabs(invoice_date: date | None, config: dict[str, Any]) -> set[Decimal]:
    """Return allowed GST slabs from config based on the invoice date."""
    gst_cfg = config["gst"]
    effective = parse_date(gst_cfg["gst2_effective_date"])
    if invoice_date is not None and effective is not None and invoice_date < effective:
        raw_slabs = gst_cfg["slabs_legacy"]
    else:
        raw_slabs = gst_cfg["slabs_gst2"]
    slabs: set[Decimal] = set()
    for s in raw_slabs:
        dec = parse_decimal(str(s))
        if dec is not None:
            slabs.add(dec)
    return slabs
