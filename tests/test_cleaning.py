"""Tests for cleaning quarantine behavior."""

from __future__ import annotations

import pandas as pd

from financial_data_automation.cleaning import clean_data
from financial_data_automation.validation import validate_schema


def test_cleaning_returns_rejected_rows() -> None:
    df = pd.DataFrame(
        {
            "transaction_id": ["1", "1", "2", "3"],
            "date": ["2026-01-01", "2026-01-01", "bad-date", "2026-01-03"],
            "description": ["ok", "ok", "travel", ""],
            "amount": [10, 10, 20, "xyz"],
        }
    )
    report = validate_schema(df)
    cleaned, rejected = clean_data(report["coerced_frame"])
    assert "reject_reason" in rejected.columns
    # Cleaning must partition rows: nothing silently dropped.
    assert len(cleaned) + len(rejected) == len(df)
    assert len(cleaned) == 1
    assert len(rejected) == 3
    assert set(rejected["reject_reason"]) == {
        "exact_duplicate_row",
        "invalid_date",
        "invalid_amount",
    }


def test_quarantine_preserves_units_order_and_repeated_index() -> None:
    import warnings

    frame = pd.DataFrame({
        "transaction_id": ["A", "B", "C", "D", "D"],
        "date": pd.to_datetime([None, "2026-01-01", "2026-01-02", "2026-01-03", "2026-01-03"]),
        "description": ["first", "second", "keep", "dup", "dup"],
        "amount": [1.0, float("nan"), 3.0, 4.0, 4.0],
        "elapsed": pd.to_timedelta([None, 5, 6, 7, 7], unit="s"),
    }, index=[8, 8, 9, 9, 9])
    before = frame.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        clean, rejected = clean_data(frame)
    pd.testing.assert_frame_equal(frame, before)
    pd.testing.assert_frame_equal(clean, frame.iloc[[2, 3]].reset_index(drop=True))
    pd.testing.assert_frame_equal(
        rejected.drop(columns="reject_reason"), frame.iloc[[4, 0, 1]].reset_index(drop=True)
    )
    assert rejected["reject_reason"].tolist() == ["exact_duplicate_row", "invalid_date", "invalid_amount"]
