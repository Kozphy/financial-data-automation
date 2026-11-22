"""Deterministic financial metrics for cleaned transaction data."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import pandas as pd

from financial_data_automation.money import decimal_sum, money_value


def compute_financial_summary(df: pd.DataFrame) -> dict[str, Any]:
    """
    Compute core financial metrics from cleaned rows.

    Gross profit/margin use only rows with both amount and cost present.
    Missing cost is not treated as zero. Margin denominator is that subset's
    total amount; returns None when the denominator is zero.
    """
    if df.empty:
        summary: dict[str, Any] = {
            "record_count": 0,
            "total_amount": "0.00",
            "average_amount": None,
            "minimum_amount": None,
            "maximum_amount": None,
            "money_policy": "decimal-half-up",
        }
    else:
        amounts = [money_value(value) for value in df["amount"].tolist()]
        valid_amounts = [amount for amount in amounts if amount is not None]
        exact_total = decimal_sum(valid_amounts)
        average = (
            (exact_total / len(valid_amounts)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if valid_amounts
            else None
        )
        summary = {
            "record_count": len(df),
            "total_amount": format(exact_total, ".2f"),
            "average_amount": format(average, ".2f") if average is not None else None,
            "minimum_amount": format(min(valid_amounts), ".2f")
            if valid_amounts
            else None,
            "maximum_amount": format(max(valid_amounts), ".2f")
            if valid_amounts
            else None,
            "money_policy": "decimal-half-up",
        }

    if "cost" in df.columns and not df.empty:
        usable_pairs = [
            (money_value(amount), money_value(cost))
            for amount, cost in zip(
                df["amount"].tolist(), df["cost"].tolist(), strict=False
            )
        ]
        usable_pairs = [
            (amount, cost)
            for amount, cost in usable_pairs
            if amount is not None and cost is not None
        ]
        if usable_pairs:
            gross_profit = decimal_sum(amount - cost for amount, cost in usable_pairs)
            summary["gross_profit"] = format(gross_profit, ".2f")
            total_amount = decimal_sum(amount for amount, _ in usable_pairs)
            if total_amount == 0:
                summary["gross_margin"] = None
            else:
                summary["gross_margin"] = float(gross_profit / total_amount)
        else:
            summary["gross_profit"] = None
            summary["gross_margin"] = None

    return summary


def compute_monthly_totals(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate total amount by calendar month."""
    if df.empty or "date" not in df.columns:
        return pd.DataFrame(columns=["month", "total_amount", "record_count"])

    working = df.copy()
    working["month"] = pd.to_datetime(working["date"]).dt.to_period("M").astype(str)
    rows: list[dict[str, Any]] = []
    for month, group in working.groupby("month", sort=True):
        exact = decimal_sum(group["amount"].tolist())
        rows.append(
            {
                "month": str(month),
                "total_amount": format(exact, ".2f"),
                "record_count": len(group),
            }
        )
    if not rows:
        return pd.DataFrame(
            columns=["month", "total_amount", "total_amount_exact", "record_count"]
        )
    grouped = pd.DataFrame(rows)
    return grouped


def compute_quality_score(input_rows: int, clean_rows: int) -> float:
    """
    Quality score = valid (cleaned) records / total input records.

    Returns 0.0 when there are no input rows.
    """
    if input_rows <= 0:
        return 0.0
    return round(clean_rows / input_rows, 6)
