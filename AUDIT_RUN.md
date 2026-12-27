# Verify a financial reporting run

From the repository root with the usual pipeline dependencies installed, choose a **new** private directory outside the checkout. For example, if the parent folder is private:

```sh
python audit_run.py create data/sample/sample_transactions_zh_tw.csv ../review-001 --language zh-TW
```

Save the printed 64-character SHA-256 digest separately in a trusted review record. Record the operator, source, code revision and approval there. Send the reviewer the original input and run folder through a confidential channel. The folder includes sensitive reports, a single audit.jsonl entry and manifest.json. Temporary input copies use generic names.

The reviewer can use Python 3.12 alone. Replace DIGEST with the independently retained value:

```sh
python audit_run.py verify data/sample/sample_transactions_zh_tw.csv ../review-001 --sha256 DIGEST
```

If using a custom mapping, add the same `--mapping FILE` to both commands. Preserve exact bytes, including line endings. Verification prints the run ID and exits zero on a match. Treat any nonzero exit as unverified. Preserve failed runs for review and use a new folder to retry.

Creation checks input count against clean plus rejected counts. Verification checks the manifest, input, mapping, audit record and four listed reports. Extra files are ignored. Matching bytes cannot establish who ran the job, whether the original data was accurate, or whether individual transactions were classified correctly. Replacing both the folder and trusted digest defeats this check.

Run the integration tests with pipeline dependencies installed:

```sh
python -m unittest discover -s tests -p test_audit_run.py
```
