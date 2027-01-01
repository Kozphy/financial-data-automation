"""Write cleaned data, rejects, and financial reports to disk."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from financial_data_automation.i18n import (
    Language,
    check_label,
    localize_frame,
    normalize_language,
    reject_label,
    sheet_names,
)


def write_reports(
    cleaned_df: pd.DataFrame,
    rejected_df: pd.DataFrame,
    summary: dict[str, Any],
    monthly_df: pd.DataFrame,
    quality_rows: list[dict[str, Any]],
    output_dir: str | Path,
    *,
    language: str = "en",
) -> list[str]:
    """
    Persist pipeline outputs under ``output_dir``.

    Returns relative-style output filenames (as Path names under output_dir).
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    lang = normalize_language(language)

    cleaned_path = out / "cleaned_data.xlsx"
    rejected_path = out / "rejected_rows.xlsx"
    summary_path = out / "financial_summary.xlsx"
    quality_path = out / "quality_report.csv"

    cleaned_out = localize_frame(cleaned_df, lang)
    rejected_out = _localize_rejected(rejected_df, lang)
    summary_out = localize_frame(pd.DataFrame([summary]), lang)
    monthly_out = localize_frame(monthly_df, lang)
    quality_out = _localize_quality(quality_rows, lang)
    summary_sheet, monthly_sheet, quality_sheet = sheet_names(lang)

    cleaned_out.to_excel(cleaned_path, index=False)
    rejected_out.to_excel(rejected_path, index=False)

    with pd.ExcelWriter(summary_path, engine="openpyxl") as writer:
        summary_out.to_excel(writer, sheet_name=summary_sheet, index=False)
        monthly_out.to_excel(writer, sheet_name=monthly_sheet, index=False)
        quality_out.to_excel(writer, sheet_name=quality_sheet, index=False)

    quality_out.to_csv(quality_path, index=False)

    return [
        cleaned_path.name,
        rejected_path.name,
        summary_path.name,
        quality_path.name,
    ]


def _localize_rejected(rejected_df: pd.DataFrame, language: Language) -> pd.DataFrame:
    out = rejected_df.copy()
    if language == "zh-TW" and "reject_reason" in out.columns:
        out["reject_reason_label"] = [
            reject_label(value, language) for value in out["reject_reason"].tolist()
        ]
    return localize_frame(out, language)


def _localize_quality(quality_rows: list[dict[str, Any]], language: Language) -> pd.DataFrame:
    quality_df = pd.DataFrame(quality_rows)
    if language == "zh-TW" and "check" in quality_df.columns:
        quality_df.insert(
            1,
            "label",
            [check_label(str(value), language) for value in quality_df["check"].tolist()],
        )
    return localize_frame(quality_df, language)


def verify_outputs(output_dir: str | Path, expected_names: list[str]) -> list[str]:
    """Return list of missing expected output file names."""
    out = Path(output_dir)
    missing = [name for name in expected_names if not (out / name).exists()]
    return missing


def verify_amounts(
    output_dir: Path,
    cleaned: pd.DataFrame,
    rejected: pd.DataFrame,
    clean_total: str,
    language: Language,
) -> None:
    """Check stored Excel numbers before publishing successful audit evidence."""
    labels = localize_frame(
        pd.DataFrame(columns=["amount", "total_amount", "month", "transaction_id"]), language
    )
    amount, total, month, id_label = labels.columns

    def read(name: str, sheet: int = 0) -> pd.DataFrame:
        return pd.read_excel(output_dir / name, sheet_name=sheet, dtype=object,
                             keep_default_na=False, engine="openpyxl")

    def number(value: Any) -> Decimal:
        if type(value) not in (int, float) or not Decimal(str(value)).is_finite():
            raise ValueError("Missing or nonnumeric amount in Excel output")
        return Decimal(str(value))

    for name, frame in (("cleaned_data.xlsx", cleaned), ("rejected_rows.xlsx", rejected)):
        stored = read(name)
        if amount not in stored or len(stored) != len(frame):
            raise ValueError(f"Invalid amount column or row count in {name}")
        # A correct amount on the wrong (e.g. truncated) ID is not reconciled.
        for row, (key, saved) in enumerate(zip(frame["transaction_id"], stored[id_label]), 2):
            expected_id = "" if pd.isna(key) else str(key)
            if str(saved) != expected_id:
                raise ValueError(f"Excel transaction ID mismatch in {name} at row {row}")
        for row, (expected, actual) in enumerate(zip(frame["amount"], stored[amount]), 2):
            if pd.isna(expected) and frame is rejected and actual == "":
                continue
            if number(actual) != Decimal(str(expected)):
                raise ValueError(f"Excel amount mismatch in {name} at row {row}")

    summary = read("financial_summary.xlsx")
    if len(summary) != 1 or number(summary.at[0, total]) != Decimal(clean_total):
        raise ValueError("Excel summary amount mismatch")

    monthly = read("financial_summary.xlsx", 1)
    expected_totals: dict[str, Decimal] = {}
    for date, value in zip(cleaned["date"], cleaned["amount"]):
        key = pd.Timestamp(date).strftime("%Y-%m")
        expected_totals[key] = expected_totals.get(key, Decimal(0)) + Decimal(str(value))
    stored_totals = {str(k): number(v) for k, v in zip(monthly[month], monthly[total])}
    if len(stored_totals) != len(monthly) or stored_totals != expected_totals:
        raise ValueError("Excel monthly amount mismatch")
