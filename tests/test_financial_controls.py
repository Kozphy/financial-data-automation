"""Offline tests. From the project root run python -m unittest discover -s tests -p test_financial_controls.py with src on PYTHONPATH."""
import json
import math
import tempfile
import unittest
from pathlib import Path
from itertools import permutations

import pandas as pd

from financial_data_automation.analytics import compute_financial_summary, compute_monthly_totals
from financial_data_automation.cleaning import clean_data
from financial_data_automation.formats import parse_amount_value
from financial_data_automation.pipeline import run_pipeline
from financial_data_automation.validation import validate_schema


def sample(amounts, ids=None, **fields):
    return pd.DataFrame(dict(transaction_id=ids or [f"T{i}" for i in range(len(amounts))],
                             amount=amounts, date="2026-01-01", description="sale", **fields))


def partition(frame):
    return clean_data(validate_schema(frame)["coerced_frame"])


class FinanceControls(unittest.TestCase):
    def test_spaced_currency_before_reporting(self):
        for xlsx in (False, True):
            for code in ("U S D 100", "Ｕ　Ｓ　＄１００", "U,S,D100"):
                with self.subTest(code=code, xlsx=xlsx):
                    with self.assertRaisesRegex(ValueError, "Mixed currencies"):
                        self.pipeline(sample(["NT$100", code]), xlsx)
                    self.assertFalse((self.out / "financial_summary.xlsx").exists())
                    self.assertEqual(json.loads(self.log.read_text())["status"], "failed")

    def test_spaced_currency_in_optional_fields(self):
        for field in ("cost", "unit_price"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "Mixed currencies"):
                partition(sample(["NT$500"], **{field: ["U S D 5"]}))

    def test_spaced_same_currency(self):
        clean, rejected = partition(sample(["U S D 1,200", "(US$ 200)"], currency=["USD", "USD"]))
        self.assertTrue(rejected.empty)
        self.assertEqual(compute_financial_summary(clean)["total_amount"], 1000)

    def test_embedded_fx_and_declarations(self):
        for frame in [sample(["NT$100", "USD 100"]), sample(["ＵＳ＄１０", "NTD 20"]),
                      sample([10, 20], currency=["USD", "eur"]),
                      sample(["US$22"], currency=["TWD"]), sample(["CNY 100"], cost=["USD 50"]),
                      sample([10, 20], currency=["JPY", ""])]:
            with self.subTest(frame=frame), self.assertRaisesRegex(ValueError, "currenc"):
                partition(frame)

    def test_aggregate_guards(self):
        for fn in (compute_financial_summary, compute_monthly_totals):
            with self.assertRaises(ValueError):
                fn(sample([1, 2], currency=["TWD", "USD"]))
            with self.assertRaises(ValueError):
                fn(sample([1, math.inf]))
            with self.assertRaises(ValueError):
                fn(sample([1e308, 1e308]))

    def test_local_formats_aliases_and_refunds(self):
        df, bad = partition(sample(["NT$1,234.50", "(234.50)"], currency=["TWD", "NTD"]))
        self.assertTrue(bad.empty)
        self.assertEqual(compute_financial_summary(df)["total_amount"], 1000.0)
        self.assertEqual(compute_monthly_totals(df)["total_amount"].tolist(), [1000.0])

    def test_both_orders_no_winner(self):
        for values in ([100, 900], [900, 100]):
            ok, bad = partition(sample(values, ["X", "X"]))
            self.assertTrue(ok.empty)
            self.assertEqual(sorted(bad.amount), [100, 900])
            self.assertEqual(set(bad.reject_reason), {"conflicting_transaction_id"})

    def test_permutations_with_copy_lose_no_rows(self):
        for values in set(permutations([100, 900, 100])):
            ok, bad = partition(sample(list(values)+[7], ["X", " X ", "X", "Y"]))
            self.assertEqual(ok.amount.tolist(), [7])
            self.assertEqual(sorted(bad.amount), [100, 100, 900])
            self.assertEqual(set(bad.reject_reason), {"conflicting_transaction_id"})

    def test_exact_duplicate_once(self):
        ok, bad = partition(sample([10, 10], ["X", "X"]))
        self.assertEqual(ok.amount.tolist(), [10])
        self.assertEqual(bad.reject_reason.tolist(), ["exact_duplicate_row"])

    def test_invalid_nonfinite_numbers(self):
        for v in [math.inf, -math.inf, math.nan, "INF", "-Infinity", "1e999", "(inf)"]:
            with self.subTest(value=v):
                self.assertTrue(math.isnan(parse_amount_value(v)))
                ok, bad = partition(sample([v, 50]))
                self.assertEqual(bad.reject_reason.tolist(), ["invalid_amount"])
                self.assertEqual(compute_financial_summary(ok)["total_amount"], 50)

    def test_nonfinite_optional_fields_stop(self):
        for key in ("cost", "unit_price", "quantity"):
            with self.assertRaises(ValueError):
                partition(sample([1], **{key: ["inf"]}))

    def pipeline(self, frame, xlsx=False):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        source = self.root / ("in.xlsx" if xlsx else "in.csv")
        if xlsx:
            frame.to_excel(source, index=False)
        else:
            frame.to_csv(source, index=False)
        self.out = self.root / "reports"
        self.log = self.root / "audit.jsonl"
        return run_pipeline(source, output_dir=self.out, evidence_path=self.log)

    def test_file_rejected_before_reporting(self):
        for xlsx in (False, True):
            with self.assertRaisesRegex(ValueError, "Mixed currencies"):
                self.pipeline(sample([100, 100], currency=["USD", "TWD"]), xlsx)
            self.assertFalse((self.out / "financial_summary.xlsx").exists())
            self.assertEqual(json.loads(self.log.read_text())["status"], "failed")

    def test_bank_fields_before_aggregation(self):
        bank = sample([0, 0], debit=["USD 100", ""], credit=["", "NT$50"]).drop(columns="amount")
        with self.assertRaisesRegex(ValueError, "Mixed currencies"):
            self.pipeline(bank)

    def test_reports_and_evidence(self):
        for xlsx in (False, True):
            r = self.pipeline(sample(["100", "900", "inf", "7", "7"], ["X","X","Y","Z","Z"]), xlsx)
            self.assertEqual((r["input_rows"], r["clean_rows"], r["rejected_rows"]), (5,1,4))
            self.assertEqual(pd.read_excel(self.out / "financial_summary.xlsx").total_amount.iloc[0],7)
            self.assertCountEqual(pd.read_excel(self.out / "rejected_rows.xlsx").reject_reason,
                                  ["conflicting_transaction_id"]*2+["invalid_amount","exact_duplicate_row"])
            self.assertEqual(json.loads(self.log.read_text())["duplicates_removed"], 3)

    def test_repository_samples(self):
        for name,counts in [("sample_transactions",(9,3,6)), ("sample_transactions_zh_tw",(8,4,4)),
                            ("sample_bank_statement_zh_tw",(2,2,0))]:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(__file__).resolve().parents[1]/"data"/"sample"/(name+".csv")
                res = run_pipeline(path, output_dir=Path(tmp)/"output", evidence_path=Path(tmp)/"log.jsonl")
                self.assertEqual(tuple(res[k] for k in ["input_rows","clean_rows","rejected_rows"]), counts)
