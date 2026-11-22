"""Exact money helpers for financial report generation."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")


def to_decimal(value: object) -> Decimal | None:
    """Convert a scalar to a finite Decimal, returning None for missing/invalid values."""
    if value is None:
        return None
    try:
        text = str(value).strip()
        if not text:
            return None
        amount = Decimal(text)
        return amount if amount.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def money_value(value: object) -> Decimal | None:
    """Convert a scalar to cents using the documented half-up rounding policy."""
    amount = to_decimal(value)
    if amount is None:
        return None
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def decimal_sum(values: Iterable[object]) -> Decimal:
    """Sum valid values exactly at two-decimal precision."""
    total = Decimal("0.00")
    for value in values:
        amount = money_value(value)
        if amount is not None:
            total += amount
    return total.quantize(CENT, rounding=ROUND_HALF_UP)


def neutralize_formula(value: object) -> object:
    """Neutralize spreadsheet formula prefixes while preserving ordinary text."""
    if isinstance(value, str) and value.lstrip(" \t\r\n").startswith(
        ("=", "+", "-", "@")
    ):
        return "'" + value
    return value
