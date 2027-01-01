"""Cleaning transforms that quarantine invalid rows instead of hiding them."""

from __future__ import annotations

import pandas as pd

from financial_data_automation.validation import REQUIRED_COLUMNS


def _normalize_strings(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.select_dtypes(include=["object", "string"]).columns:
        out[col] = out[col].map(
            lambda v: v.strip() if isinstance(v, str) else v
        )
    return out


def clean_data(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Clean a validated/coerced transaction frame.

    Returns
    -------
    cleaned_df, rejected_df
        Rejected rows include a ``reject_reason`` column.
    """
    # Each rejection is a row of the same normalized input. Select by position
    # once to preserve datetime/timedelta units, including all-NaT groups.
    source = _normalize_strings(df).reset_index(drop=True)
    working = source
    rejected_positions: list[int] = []
    reasons: list[str] = []

    def quarantine(mask: pd.Series, reason: str) -> None:
        nonlocal working
        if mask.any():
            positions = working.index[mask].tolist()
            rejected_positions.extend(positions)
            reasons.extend([reason] * len(positions))
            working = working.loc[~mask]

    def partition() -> tuple[pd.DataFrame, pd.DataFrame]:
        rejected = source.iloc[rejected_positions].reset_index(drop=True)
        rejected["reject_reason"] = pd.Series(reasons, dtype="object")
        return working.reset_index(drop=True), rejected

    # Repeated copies of a single normalized row may collapse. Distinct
    # versions of the same ID must all be quarantined, including copies.
    if "transaction_id" in working.columns:
        distinct = working.drop_duplicates()["transaction_id"].astype("string").str.strip()
        conflicting = distinct[distinct.notna() & distinct.ne("") & distinct.duplicated(False)]
        mask = working["transaction_id"].astype("string").str.strip().isin(conflicting)
        quarantine(mask, "conflicting_transaction_id")

    quarantine(working.duplicated(keep="first"), "exact_duplicate_row")

    for col in REQUIRED_COLUMNS:
        if col not in working.columns:
            quarantine(pd.Series(True, index=working.index), f"missing_column_{col}")
            return partition()

    missing_id = working["transaction_id"].isna() | (
        working["transaction_id"].astype(str).str.strip() == ""
    )
    quarantine(missing_id, "missing_transaction_id")
    quarantine(working["date"].isna(), "invalid_date")
    quarantine(working["amount"].isna(), "invalid_amount")

    missing_description = working["description"].isna() | (
        working["description"].astype(str).str.strip() == ""
    )
    quarantine(missing_description, "missing_description")

    for col in ("quantity", "unit_price", "cost"):
        if col in working.columns:
            quarantine(working[col].notna() & (working[col] < 0), f"negative_{col}")

    return partition()
