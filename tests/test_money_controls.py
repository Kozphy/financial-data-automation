from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from financial_data_automation.cleaning import clean_data
from financial_data_automation.money import decimal_sum
from financial_data_automation.pipeline import run_pipeline
from financial_data_automation.reporting import write_reports


def test_decimal_sum_is_exact():
    assert decimal_sum([0.1, 0.2, 0.3]) == Decimal("0.60")


def test_quantity_price_mismatch_is_quarantined():
    frame = pd.DataFrame(
        {
            "transaction_id": ["TXN-1"],
            "date": pd.to_datetime(["2026-01-01"]),
            "description": ["Item"],
            "amount": [100.0],
            "quantity": [2.0],
            "unit_price": [40.0],
        }
    )
    cleaned, rejected = clean_data(frame)
    assert cleaned.empty
    assert rejected.iloc[0]["reject_reason"] == "inconsistent_quantity_price"


def test_excel_formula_prefix_is_neutralized(tmp_path: Path):
    cleaned = pd.DataFrame({"description": ["=1+1"]})
    rejected = pd.DataFrame({"description": []})
    write_reports(
        cleaned,
        rejected,
        {"record_count": 1, "total_amount": "0.00"},
        pd.DataFrame(columns=["month", "total_amount"]),
        [{"check": "=1+1", "value": "=2+2"}],
        tmp_path,
    )
    workbook = load_workbook(tmp_path / "cleaned_data.xlsx")
    assert workbook.active["A2"].value == "'=1+1"
    assert "'=1+1" in (tmp_path / "quality_report.csv").read_text(encoding="utf-8")


def test_mixed_currency_is_blocked(tmp_path: Path):
    input_path = tmp_path / "mixed.csv"
    pd.DataFrame(
        {
            "transaction_id": ["USD-1", "EUR-1"],
            "date": ["2026-01-01", "2026-01-02"],
            "description": ["USD sale", "EUR sale"],
            "amount": [100.0, 100.0],
            "currency": ["USD", "EUR"],
        }
    ).to_csv(input_path, index=False)

    try:
        run_pipeline(
            input_path,
            output_dir=tmp_path / "out",
            evidence_path=tmp_path / "audit.jsonl",
        )
    except ValueError as exc:
        assert "Mixed-currency" in str(exc)
    else:
        raise AssertionError("mixed-currency pipeline run unexpectedly succeeded")


def test_success_evidence_reconciles_parseable_amounts(tmp_path: Path):
    input_path = tmp_path / "partial.csv"
    pd.DataFrame(
        {
            "transaction_id": ["good", "bad"],
            "date": ["2026-01-01", "2026-01-02"],
            "description": ["good row", "invalid amount"],
            "amount": ["10.00", "not-money"],
        }
    ).to_csv(input_path, index=False)
    evidence_path = tmp_path / "audit.jsonl"
    result = run_pipeline(
        input_path, output_dir=tmp_path / "out", evidence_path=evidence_path
    )
    record = json.loads(evidence_path.read_text(encoding="utf-8").splitlines()[0])

    assert result["status"] == "success"
    assert record["input_parseable_amount_total"] == "10.00"
    assert record["clean_amount_total"] == "10.00"
    assert record["rejected_amount_total"] == "0.00"
    assert record["reconciliation_variance"] == "0.00"
    assert record["unparseable_amount_rows"] == 1
