import pandas as pd
import pytest
from openpyxl import load_workbook
from financial_data_automation.pipeline import run_pipeline

@pytest.mark.parametrize("fmt", ["csv","xlsx"])
@pytest.mark.parametrize("ids", [["001","1"],["123456789012345678","123456789012345679"]])
def test_preserve_text_ids(tmp_path,fmt,ids):
    source = tmp_path / ("input."+fmt)
    frame = pd.DataFrame(dict(transaction_id=ids,date="2026-01-01",description="sample",amount=["1.01","2.02"],currency="USD"))
    (frame.to_csv if fmt=="csv" else frame.to_excel)(source,index=False)
    run_pipeline(source,output_dir=tmp_path/"out",evidence_path=tmp_path/"log")
    rows = load_workbook(tmp_path/"out/cleaned_data.xlsx").active.values
    index = next(rows).index("transaction_id")
    assert [row[index] for row in rows] == ids
