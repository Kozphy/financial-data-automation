"""From the project root: python -m unittest discover -s tests -p test_workload_review.py"""
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import workload_review as wr

BANK = ROOT / "data/sample/sample_bank_statement_zh_tw.csv"
SALES = ROOT / "data/sample/sample_transactions_zh_tw.csv"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.out = self.base / "out"

    def source(self, rows):
        path = self.base / "input.csv"
        path.write_text("transaction_id,date,description,amount,currency\n" + rows, encoding="utf8")
        return path

    def run_one(self, path):
        return wr.review([path], self.out)["entries"][0]

    def test_priority_partial_and_duplicate(self):
        copy = self.base / "copy.csv"
        copy.write_bytes(SALES.read_bytes())
        with patch.object(wr, "run_pipeline", wraps=wr.run_pipeline) as pipeline:
            result = wr.review([BANK, SALES, copy], self.out)
        self.assertEqual(pipeline.call_count, 2)
        a, b, c = result["entries"]
        self.assertEqual((a["status"], a["clean"]), ("CHECKED", 2))
        self.assertEqual((b["status"], b["clean"], b["rejected"], b["unknown_amounts"]),
                         ("HOLD", 4, 4, 1))
        self.assertEqual(c["duplicate_of"], 2)
        self.assertEqual(c["status"], "HOLD")
        summary = (self.out / "review.md").read_text(encoding="utf8")
        self.assertLess(summary.index("## HOLD"), summary.index("## CHECKED"))
        self.assertNotIn("TXN-101", summary)
        for i, total in [(1, "48750"), (2, "4900.50")]:
            audit = json.loads((self.out / f"item-{i:03}/audit.jsonl").read_text(encoding="utf8"))
            self.assertEqual(Decimal(audit["reconciliation"]["clean_amount_total"]), Decimal(total))

    def test_block_mixed_currency(self):
        path = self.source("1,2024-01-01,x,5,TWD\n2,2024-01-01,x,9,USD\n")
        result = wr.review([path, path, BANK], self.out)
        self.assertEqual([r["status"] for r in result["entries"]], ["BLOCKED", "BLOCKED", "CHECKED"])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse((self.out / "item-001/financial_summary.xlsx").exists())

    def test_conflicts_quarantined(self):
        path = self.source("01,2024-01-01,x,5,TWD\n01,2024-01-01,x,6,TWD\n02,2024-01-02,y,7,TWD\n")
        result = self.run_one(path)
        self.assertEqual(result["reasons"], {"conflicting_transaction_id": 2})
        self.assertEqual(result["status"], "HOLD")

    def test_nonfinite(self):
        result = self.run_one(self.source("01,2024-01-01,x,inf,TWD\n02,2024-01-01,y,7,TWD\n"))
        self.assertEqual((result["status"], result["unknown_amounts"]), ("HOLD", 1))

    def test_excel_text_ids(self):
        source = self.base / "data.xlsx"
        pd.DataFrame({"transaction_id": ["001", "1"], "description": ["x","y"],
                      "amount": [12, 4], "date": ["2024-01-01"]*2}).to_excel(source, index=False)
        row = self.run_one(source)
        self.assertEqual((row["status"], row["release"]), ("CHECKED", "HUMAN_ONLY"))
        output = pd.read_excel(self.out / "item-001/cleaned_data.xlsx", dtype=str)
        self.assertEqual(output.transaction_id.tolist(), ["001", "1"])

    def test_injected_change(self):
        original = wr.run_pipeline
        def changed(*args, **kw):
            result = original(*args, **kw)
            (kw["output_dir"] / "quality_report.csv").write_bytes(b"changed")
            return result
        with patch.object(wr, "run_pipeline", changed):
            self.assertEqual(self.run_one(BANK)["status"], "BLOCKED")

    def test_no_overwrite(self):
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            self.run_one(BANK)

    def test_one_recovery(self):
        read = wr.sha256_file
        with patch.object(wr, "sha256_file", side_effect=[InterruptedError(), read(BANK), read(BANK)]):
            result = wr.review([BANK], self.out, retry_read=True)
        self.assertEqual((result["status"], result["read_retries"]), ("CHECKED", 1))

    def test_budget_across_batch(self):
        with patch.object(wr, "sha256_file", side_effect=BlockingIOError) as read:
            result = wr.review([BANK, SALES], self.out, retry_read=True)
        self.assertEqual(read.call_count, 3)
        self.assertEqual((result["status"], result["read_retries"]), ("BLOCKED", 1))

    def test_no_implicit_retry(self):
        with patch.object(wr, "sha256_file", side_effect=InterruptedError) as read:
            self.assertEqual(self.run_one(BANK)["status"], "BLOCKED")
        self.assertEqual(read.call_count, 1)

    def test_normal_reject(self):
        path = self.source("01,2024-01-01,x,5,TWD\n02,invalid,y,6,TWD\n")
        self.assertEqual(self.run_one(path)["status"], "REVIEW")
