import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from financial_data_automation import formats
from financial_data_automation.ingestion import load_data

class Iteration(unittest.TestCase):
    def test_bounded_probe(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.csv'
            for encoding in ('utf-8-sig','utf-16','cp950'):
                p.write_text('id,amount\n甲,2\n',encoding=encoding)
                with patch.object(Path,'read_bytes',side_effect=AssertionError('full read')):
                    self.assertEqual(load_data(p).iloc[0,0],'甲')

    def test_repeated_dates(self):
        s=pd.Series(['2026-01-01','113/05/01','bad',None,'2026-01-01','113/05/01',pd.Timestamp('2024-01-01')],index=range(10,17))
        expected=pd.to_datetime(s.map(formats.parse_date_value),errors='coerce')
        with patch.object(formats,'parse_date_value',wraps=formats.parse_date_value) as parse:
            pd.testing.assert_series_equal(expected,formats.parse_date_series(s))
            self.assertEqual(parse.call_count,5)

    def test_integer_wraparound(self):
        from financial_data_automation.analytics import compute_financial_summary, compute_monthly_totals
        frame=pd.DataFrame(dict(amount=[2**62]*2, date=['2024-01-01']*2,cost=[0,0]))
        summary=compute_financial_summary(frame)
        self.assertEqual(summary["total_amount"],2**63)
        self.assertEqual(summary["gross_profit"],2**63)
        self.assertEqual(compute_monthly_totals(frame).total_amount.iloc[0],2**63)

    def test_cancellation(self):
        from financial_data_automation.analytics import compute_financial_summary
        self.assertEqual(compute_financial_summary(pd.DataFrame({"amount":[1e16,1.,-1e16]}))["total_amount"],1.)

    def test_small_profit(self):
        from financial_data_automation.analytics import compute_financial_summary
        d = pd.DataFrame({"amount":[1e16,1.],"cost":[1e16,0.]})
        self.assertEqual(compute_financial_summary(d)["gross_profit"],1.)
