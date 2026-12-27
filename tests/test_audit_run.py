"""Integration checks against the bundled Taiwan sample."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_run import create, verify

SAMPLE = Path(__file__).resolve().parents[1] / "data/sample/sample_transactions_zh_tw.csv"


class AuditRunTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "reports"
        self.source = Path(tmp.name) / "source.csv"
        self.source.write_bytes(SAMPLE.read_bytes())
        self.pin = create(self.source, self.folder, language="zh-TW")

    def test_reconcile_and_refuse_overwrite(self):
        record = json.loads((self.folder / "audit.jsonl").read_bytes())
        self.assertEqual(record["input_rows"], record["clean_rows"] + record["rejected_rows"])
        with self.assertRaises(FileExistsError):
            create(self.source, self.folder)
        self.assertEqual(verify(self.source, self.folder, self.pin), record["run_id"])

    def test_changed_bytes(self):
        for path in [self.source, *self.folder.iterdir()]:
            with self.subTest(path=path.name):
                data = path.read_bytes()
                path.write_bytes(data + b"x")
                with self.assertRaises(ValueError):
                    verify(self.source, self.folder, self.pin)
                path.write_bytes(data)

    def test_missing_report(self):
        (self.folder / "cleaned_data.xlsx").unlink()
        with self.assertRaises(FileNotFoundError):
            verify(self.source, self.folder, self.pin)

    def test_mapping_required(self):
        mapping = self.source.with_name("rules.csv")
        mapping.write_text("source,target\n金額,amount\n", encoding="utf-8")
        folder = self.folder.with_name("mapped")
        pin = create(self.source, folder, mapping)
        verify(self.source, folder, pin, mapping)
        with self.assertRaises(ValueError):
            verify(self.source, folder, pin)
