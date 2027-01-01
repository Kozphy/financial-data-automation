"""Local review checks for financial-data-automation PR #9."""
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import unittest

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import workload_review as wr


class ExportAmountTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.src = Path(temporary.name) / "example.csv"
        self.out = self.src.parent / "batch"

    def batch(self, amounts, bad_date=False):
        rows = ["transaction_id,date,description,amount,currency"]
        for n, amount in enumerate(amounts):
            date = "invalid" if bad_date and n == 0 else "2025-08-01"
            rows.append(f"T{n},{date},sample,{amount},TWD")
        self.src.write_text("\n".join(rows) + "\n", encoding="utf-8")
        result = wr.review([self.src], self.out)
        self.assertEqual(result["release"], "HUMAN_ONLY")
        return result["status"]

    def assert_preserved_or_blocked(self, values, bad_date=False):
        status = self.batch(values, bad_date)
        folder = self.out / "item-001"
        audit = json.loads((folder / "audit.jsonl").read_text(encoding="utf-8"))
        if status == "BLOCKED":
            self.assertNotEqual(audit["status"], "success")
            self.assertIn("amount", str(audit).lower())
            return
        for n, expected in enumerate(values):
            file = "rejected_rows.xlsx" if bad_date and not n else "cleaned_data.xlsx"
            sheet = load_workbook(folder / file, data_only=True).active
            amounts = {row[0]: Decimal(str(row[3])) for row in list(sheet.values)[1:]}
            self.assertEqual(amounts[f"T{n}"], Decimal(expected), f"{file}, status={status}")
        summary = load_workbook(folder / "financial_summary.xlsx", data_only=True).active
        total = sum(Decimal(v) for v in values[int(bad_date):])
        self.assertEqual(Decimal(str(summary["B2"].value)), total, f"summary, status={status}")

    def test_cent_loss(self):
        self.assert_preserved_or_blocked(["100000000000000.02"])

    def test_opposite_rounding_losses_cancel_in_totals(self):
        self.assert_preserved_or_blocked(["100000000000000.02", "-100000000000000.02"])

    def test_rejected_amount_loss(self):
        self.assert_preserved_or_blocked(["100000000000000.02", "2.00"], bad_date=True)

    def test_summary_only_loss(self):
        self.assert_preserved_or_blocked(["100000000000000", "0.02"])

    def test_regular_fractional_amounts(self):
        self.assertEqual(self.batch(["0.10", "0.20"]), "CHECKED")

    def test_regular_negative_and_zero(self):
        self.assertEqual(self.batch(["0", "-1.25", "10.50"]), "CHECKED")

    def test_blank_is_quarantined(self):
        self.assertEqual(self.batch(["", "4.5"]), "HOLD")

    def test_monthly_loss_despite_correct_grand_total(self):
        self.src.write_text(
            "transaction_id,date,description,amount,currency\n"
            "M1,2025-08-01,a,100000000000000,TWD\n"
            "M2,2025-08-01,b,0.02,TWD\n"
            "M3,2025-09-01,c,-100000000000000,TWD\n", encoding="utf-8")
        status = wr.review([self.src], self.out)["status"]
        folder = self.out / "item-001"
        if status == "BLOCKED":
            audit = json.loads((folder / "audit.jsonl").read_text(encoding="utf-8"))
            self.assertIn("monthly amount", audit["error_message"])
            return
        monthly = load_workbook(folder / "financial_summary.xlsx", data_only=True).worksheets[1]
        self.assertEqual(Decimal(str(monthly["B2"].value)), Decimal("100000000000000.02"))

    def test_all_rejected_still_held(self):
        self.assertEqual(self.batch(["4.20"], bad_date=True), "HOLD")
