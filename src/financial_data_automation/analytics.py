"""Deterministic financial metrics for cleaned transaction data."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from financial_data_automation.formats import require_one_currency


def _check_amounts(df: pd.DataFrame) -> None:
    require_one_currency(df)
    for col in ("amount", "cost"):
        if col in df:
            values = df[col].dropna() if col == "cost" else df[col]
            if not values.map(math.isfinite).all():
                raise ValueError(f"Non-finite {col} in clean data")



def _safe_total(values: pd.Series) -> float:
    """Avoid fixed-width integer wraparound and detect float overflow."""
    try:
        if pd.api.types.is_integer_dtype(values):
            exact = sum(map(int, values))
            total = float(exact)
            if total != exact:
                raise ValueError("Integer total loses precision in report")
        else:
            total = math.fsum(values)
    except OverflowError as exc:
        raise ValueError("Non-finite financial total") from exc
    if not math.isfinite(total):
        raise ValueError("Non-finite financial total")
    return total


def compute_financial_summary(df: pd.DataFrame) -> dict[str, Any]:
    """
    Compute core financial metrics from cleaned rows.

    Gross profit/margin use only rows with both amount and cost present.
    Missing cost is not treated as zero. Margin denominator is that subset's
    total amount; returns None when the denominator is zero.
    """
    _check_amounts(df)
    if df.empty:
        summary: dict[str, Any] = {
            "record_count": 0,
            "total_amount": 0.0,
            "average_amount": None,
            "minimum_amount": None,
            "maximum_amount": None,
        }
    else:
        amounts = pd.to_numeric(df["amount"], errors="coerce")
        total = _safe_total(amounts)
        summary = {
            "record_count": int(len(df)),
            "total_amount": total,
            "average_amount": total / len(amounts),
            "minimum_amount": float(amounts.min()),
            "maximum_amount": float(amounts.max()),
        }

    if "cost" in df.columns and not df.empty:
        cost = pd.to_numeric(df["cost"], errors="coerce")
        amount = pd.to_numeric(df["amount"], errors="coerce")
        # Do not invent cost=0 for missing values; only rows with both sides contribute.
        usable = amount.notna() & cost.notna()
        if usable.any():
            # Combine signed terms before rounding to preserve small profits.
            revenue = amount[usable]
            expense = cost[usable]
            if all(pd.api.types.is_integer_dtype(v) for v in (revenue, expense)):
                profit = sum(map(int, revenue)) - sum(map(int, expense))
                gross_profit = float(profit)
                if gross_profit != profit:
                    raise ValueError("Integer profit loses precision in report")
            else:
                try:
                    gross_profit = math.fsum(
                        term for a, c in zip(revenue, expense) for term in (float(a), -float(c))
                    )
                except OverflowError as exc:
                    raise ValueError("Non-finite gross profit") from exc
            summary["gross_profit"] = gross_profit
            total_amount = _safe_total(amount[usable])
            if total_amount == 0:
                summary["gross_margin"] = None
            else:
                summary["gross_margin"] = float(gross_profit / total_amount)
        else:
            summary["gross_profit"] = None
            summary["gross_margin"] = None

    if any(v is not None and not math.isfinite(v) for v in summary.values()):
        raise ValueError("Non-finite financial summary")
    return summary


def compute_monthly_totals(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate total amount by calendar month."""
    if df.empty or "date" not in df.columns:
        return pd.DataFrame(columns=["month", "total_amount", "record_count"])

    _check_amounts(df)
    working = df.copy()
    working["month"] = pd.to_datetime(working["date"]).dt.to_period("M").astype(str)
    grouped = (
        working.groupby("month", as_index=False)
        .agg(total_amount=("amount", _safe_total), record_count=("amount", "size"))
        .sort_values("month")
        .reset_index(drop=True)
    )
    if not grouped["total_amount"].map(math.isfinite).all():
        raise ValueError("Non-finite monthly total")
    return grouped


def compute_quality_score(input_rows: int, clean_rows: int) -> float:
    """
    Quality score = valid (cleaned) records / total input records.

    Returns 0.0 when there are no input rows.
    """
    if input_rows <= 0:
        return 0.0
    return round(clean_rows / input_rows, 6)
