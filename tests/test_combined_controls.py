"""Cross-check transaction quarantine against reconciliation and file evidence."""
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from financial_data_automation.integrity import sha256_file, verify_hashes
from financial_data_automation.pipeline import run_pipeline


class CombinedControls(unittest.TestCase):
    def exercise(self, suffix, mixed=False):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / ("transactions." + suffix)
            out, log = root / "reports", root / "audit.jsonl"
            rows = pd.DataFrame({
                "transaction_id": ["001", "1", "X", " X ", "Y", "Y", "Z"],
                "description": "sale",
                "date": "2026-10-01",
                "amount": ["1.01", "2.02", "9", "12", "4", "4", "inf"],
                "currency": ["TWD"] * 6 + ["USD" if mixed else "TWD"],
            })
            if suffix == "csv":
                rows.to_csv(source, index=False)
            else:
                rows.to_excel(source, index=False)
            if mixed:
                with self.assertRaisesRegex(ValueError, "Mixed currencies"):
                    run_pipeline(source, output_dir=out, evidence_path=log)
                record = json.loads(log.read_text(encoding="utf-8"))
                self.assertEqual(record["status"], "failed")
                self.assertEqual(record["input_sha256"], sha256_file(source))
                self.assertNotIn("reconciliation", record)
                self.assertFalse(list(out.glob("*")))
                return
            result = run_pipeline(source, output_dir=out, evidence_path=log)
            record = json.loads(log.read_text(encoding="utf-8"))
            self.assertEqual(record["status"], "success")
            self.assertEqual((record["input_rows"], record["clean_rows"],
                              record["rejected_rows"], record["duplicates_removed"]), (7, 3, 4, 3))
            rec = record["reconciliation"]
            self.assertEqual(rec, result["reconciliation"])
            self.assertEqual(rec["completeness"], "partial")
            self.assertEqual(rec["unparseable_source_amounts"], 1)
            self.assertEqual(rec["row_variance"], 0)
            for field, expected in [("input_amount_total", "32.03"), ("clean_amount_total", "7.03"),
                                    ("rejected_amount_total", "25"), ("amount_variance", "0")]:
                self.assertEqual(Decimal(rec[field]), Decimal(expected))
            self.assertAlmostEqual(result["summary"]["total_amount"], 7.03)
            book = load_workbook(out / "cleaned_data.xlsx", read_only=True)
            try:
                rows_out = book.active.values
                col = next(rows_out).index("transaction_id")
                self.assertEqual([row[col] for row in rows_out], ["001", "1", "Y"])
            finally:
                book.close()
            self.assertEqual(record["input_sha256"], sha256_file(source))
            self.assertTrue(record["output_sha256"])
            self.assertEqual(set(record["output_sha256"]), set(result["output_names"]))
            self.assertEqual(verify_hashes(out, record["output_sha256"]), [])
            (out / "cleaned_data.xlsx").write_bytes(b"changed synthetic output")
            self.assertEqual(verify_hashes(out, record["output_sha256"]), ["cleaned_data.xlsx"])

    def test_csv_reconciliation(self):
        self.exercise("csv")

    def test_xlsx_reconciliation(self):
        self.exercise("xlsx")

    def test_csv_mixed_currency(self):
        self.exercise("csv", mixed=True)

    def test_xlsx_mixed_currency(self):
        self.exercise("xlsx", mixed=True)
