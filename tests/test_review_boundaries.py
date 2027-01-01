"""Boundary and failure cases for the batch review CLI. Synthetic data only."""
import csv
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import workload_review as wr
from financial_data_automation.formats import parse_amount_value


class ReviewBoundaryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "export.csv"
        self.out = self.root / "run"
        self.write([("0001", "100.10")])

    def write(self, rows):
        with self.source.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["transaction_id", "date", "description", "amount"])
            for key, value in rows:
                writer.writerow([key, "2026-01-02", "synthetic", value])

    def batch(self):
        result = wr.review([self.source], self.out)
        self.assertEqual(result["release"], "HUMAN_ONLY")
        return result["status"]

    def bad_amount(self, value):
        self.write([("001", value), ("002", "0.00")])
        status = self.batch()
        self.assertIn(status, ["HOLD", "BLOCKED"], msg=f"{value} -> {parse_amount_value(value)}")
        if status == "HOLD":
            evidence = json.loads((self.out / "item-001/audit.jsonl").read_text())
            self.assertEqual(evidence["reconciliation"]["unparseable_source_amounts"], 1)
            self.assertEqual(Decimal(evidence["reconciliation"]["clean_amount_total"]), Decimal("0.00"))

    def test_comma_position(self):
        self.bad_amount("1,23")

    def test_multiple_bad_groups(self):
        self.bad_amount("1,2,3.40")

    def test_numeric_whitespace(self):
        self.bad_amount("1 2")

    def test_currency_inside_digits(self):
        self.bad_amount("12USD34")

    def test_float_rounding(self):
        self.bad_amount("9007199254740993")

    def test_underflow(self):
        self.bad_amount("1e-400")

    def test_distinct_ids_after_export(self):
        ids = ["X" * 32767 + letter for letter in "AB"]
        self.write(list(zip(ids, ["5.50", "11.30"])))
        if self.batch() != "BLOCKED":
            book = load_workbook(self.out / "item-001/cleaned_data.xlsx", read_only=True)
            try:
                stored = [row[0] for row in list(book.active.values)[1:]]
                self.assertEqual(len(set(stored)), 2, "Two distinct input IDs became identical")
                self.assertTrue(stored == ids, "ID changed during export")
            finally:
                book.close()

    def test_supported_formats(self):
        for raw, expected in [("(NT$1,234.50)", "-1234.50"), ("U S D 1,200", "1200"),
                              ("１，５００", "1500"), ("123.40-", "-123.4"),
                              ("1.50e2", "150"), (".50", "0.5"), ("200元", "200")]:
            with self.subTest(raw=raw):
                self.assertEqual(Decimal(str(parse_amount_value(raw))), Decimal(expected))

    def test_ordinary_amounts_against_integer_cents(self):
        cents = [0, -7, 1, 10, -103, 301, 5000, 99999]
        self.write([(str(i).zfill(5), str(Decimal(x) / 100)) for i, x in enumerate(cents)])
        self.assertEqual(self.batch(), "CHECKED")
        values = list(load_workbook(self.out / "item-001/cleaned_data.xlsx", data_only=True).active.values)[1:]
        self.assertEqual([row[0] for row in values], [str(i).zfill(5) for i in range(len(cents))])
        self.assertEqual([Decimal(str(row[3])) * 100 for row in values], cents)
        summary = load_workbook(self.out / "item-001/financial_summary.xlsx", data_only=True)
        self.assertEqual(Decimal(str(summary.active["B2"].value)) * 100, sum(cents))

    def test_disappearing_source(self):
        self.source.unlink()
        self.assertEqual(self.batch(), "BLOCKED")

    def test_interrupted_publish(self):
        original = Path.rename

        def renamed(path, destination):
            if path.name == "summary.tmp":
                raise OSError("simulated interruption")
            return original(path, destination)

        with patch.object(Path, "rename", renamed):
            with self.assertRaises(OSError):
                self.batch()
        self.assertFalse((self.out / "summary.json").exists())
        self.assertTrue(self.source.exists())

    def test_output_write_denied(self):
        with patch.object(wr, "run_pipeline", side_effect=PermissionError("synthetic")) as call:
            result = wr.review([self.source, self.source], self.out, retry_read=True)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(result["read_retries"], 0)
        self.assertEqual([v["status"] for v in result["entries"]], ["BLOCKED", "BLOCKED"])

    def test_source_changed_before_verification(self):
        original = wr.run_pipeline

        def change(*args, **kwargs):
            result = original(*args, **kwargs)
            self.write([("0001", "100.11")])
            return result

        with patch.object(wr, "run_pipeline", change):
            self.assertEqual(self.batch(), "BLOCKED")
