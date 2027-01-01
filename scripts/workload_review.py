"""Local review of one batch of finance exports. Never posts or approves."""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import sys
from time import perf_counter

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from financial_data_automation.integrity import sha256_file, verify_hashes
from financial_data_automation.pipeline import run_pipeline

EXPECTED = {"cleaned_data.xlsx", "rejected_rows.xlsx", "quality_report.csv",
            "financial_summary.xlsx"}


def check_run(source, digest, folder, result):
    audit = json.loads((folder / "audit.jsonl").read_text(encoding="utf-8"))
    if (audit["status"] != "success" or audit["run_id"] != result["run_id"]
            or audit["input_sha256"] != digest or sha256_file(source) != digest):
        raise ValueError("Input changed or audit mismatch")
    if set(audit["output_sha256"]) != EXPECTED:
        raise ValueError("Unexpected output set")
    if verify_hashes(folder, audit["output_sha256"]):
        raise ValueError("Output differs from evidence")
    clean = pd.read_excel(folder / "cleaned_data.xlsx", dtype=str, keep_default_na=False)
    reject = pd.read_excel(folder / "rejected_rows.xlsx", dtype=str, keep_default_na=False)
    rec = audit["reconciliation"]
    counts = (len(clean), len(reject), len(clean) + len(reject))
    keys = ("clean_rows", "rejected_rows", "input_rows")
    if (counts != tuple(audit[k] for k in keys) or not counts[2]
            or rec["row_variance"] or Decimal(rec["amount_variance"]) != 0
            or rec["completeness"] not in {"partial", "complete"}):
        raise ValueError("Incomplete or inconsistent run")
    reasons = Counter(reject["reject_reason"]) if len(reject) else Counter()
    mismatch = result["validation"]["inconsistent_quantity_price"]
    partial = rec["completeness"] == "partial"
    status = "HOLD" if partial or not len(clean) or reasons["conflicting_transaction_id"] else (
        "REVIEW" if reasons or mismatch else "CHECKED")
    return dict(status=status, rows=counts[2], clean=len(clean), rejected=len(reject),
                reasons=dict(reasons), price_flags=mismatch,
                unknown_amounts=rec["unparseable_source_amounts"],
                amount_coverage=rec["completeness"], release="HUMAN_ONLY")


def review(inputs, destination, *, retry_read=False):
    """New directory is the single-writer boundary. Reuse only within this batch."""
    start = perf_counter()
    if not inputs:
        raise ValueError("Empty batch")
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    seen, entries = {}, []
    retries = 0
    for index, source in enumerate(inputs, 1):
        row = {"input_number": index, "status": "BLOCKED", "release": "HUMAN_ONLY"}
        entries.append(row)
        try:
            ext = source.suffix.lower()
            if ext not in {".csv", ".xlsx"} or not source.is_file():
                raise ValueError("Expected a regular CSV or XLSX")
            # One additional read at most for the entire batch. Never retry a write.
            try:
                digest = sha256_file(source)
            except (InterruptedError, BlockingIOError):
                if not retry_read or retries:
                    raise
                retries += 1
                digest = sha256_file(source)
            key = (ext, digest)
            row["sha256"] = digest
            if key in seen:
                previous = seen[key]
                row.update(status=previous["status"], duplicate_of=previous["input_number"])
                continue
            seen[key] = row
            folder = destination / f"item-{index:03}"
            folder.mkdir()
            result = run_pipeline(
                source, output_dir=folder, evidence_path=folder / "audit.jsonl",
                verify_export_amounts=True,
            )
            row.update(check_run(source, digest, folder, result))
        except Exception as exc:
            # No raw values, filenames or error messages in the shareable summary.
            row["failure_type"] = type(exc).__name__
    priority = ["BLOCKED", "HOLD", "REVIEW", "CHECKED"]
    queue = sorted((r for r in entries if "duplicate_of" not in r),
                   key=lambda r: priority.index(r["status"]))
    batch = dict(status=queue[0]["status"], release="HUMAN_ONLY", entries=entries,
                 unique_items=len(queue), duplicate_inputs=len(entries)-len(queue),
                 read_retries=retries, pipeline_seconds=round(perf_counter()-start, 6))
    lines = ["# 財務覆核摘要", "", "需人工核准。重複檔保留來源序號，請確認是否屬不同帳戶。",
             "金額核對以讀入後可解析的數值為限。BLOCKED 資料夾中的檔案不得使用。", ""]
    for item in queue:
        lines.append(f"## {item['status']} · item-{item['input_number']:03}")
        if item["status"] == "BLOCKED":
            lines.append("無法完成驗證，請核對來源與本機紀錄。 " + item["failure_type"])
        else:
            lines.append("輸入 {rows} 筆，保留 {clean} 筆，隔離 {rejected} 筆。"
                         "無法解析金額 {unknown_amounts} 筆，數量單價警示 {price_flags} 筆。".format(**item))
            lines.extend(f"- {reason} × {n}" for reason, n in item["reasons"].items())
        lines.append("")
    if batch["duplicate_inputs"]:
        lines.append("## 重複檔案")
    lines.extend(f"- 第 {r['input_number']} 份與第 {r['duplicate_of']} 份一致，沿用同一份覆核。"
                 for r in entries if "duplicate_of" in r)
    (destination / "review.md").write_text("\n".join(lines), encoding="utf-8")
    # Only a fully written summary.json marks the batch as finished.
    tmp = destination / "summary.tmp"
    tmp.write_text(json.dumps(batch, indent=2), encoding="utf-8")
    tmp.rename(destination / "summary.json")
    return batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="+")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--retry-read", action="store_true", help="Allow one extra digest read per batch")
    args = parser.parse_args()
    try:
        result = review(args.inputs, args.out, retry_read=args.retry_read)
    except OSError as exc:
        print(f"BLOCKED: {type(exc).__name__}. Use a new private output directory.", file=sys.stderr)
        return 2
    print(result["status"], "HUMAN_ONLY", "review.md")
    return {"CHECKED": 0, "REVIEW": 1, "HOLD": 2, "BLOCKED": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
