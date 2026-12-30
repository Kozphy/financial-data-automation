# Financial controls practice

- [Change management workpaper](ITGC.md) covers one historical change. Approval and execution evidence remain incomplete.
- [Independent exercise](Assessment.md) uses [synthetic transactions](exercise.csv). This is a task, not a completed assessment.

## Independent review

Test [PR #6](https://github.com/Kozphy/financial-data-automation/pull/6) and [PR #7](https://github.com/Kozphy/financial-data-automation/pull/7) in separate clean checkouts with the workflow dependencies. Run `python -m pytest -q -ra`. Check offsetting edits and swapped amounts on #6. Check mixed currencies and reversed conflicting rows on #7. Record the SHA, environment, command, expected and observed results, defects and decision. Repeat on the combined pipeline before release.

## Pilot acceptance checklist

Use anonymized single-currency data. Agree on duplicate handling before processing. Deliver a cleaned CSV, row-level exception log and reconciliation summary. Verify input rows equal accepted plus rejected rows. Reconcile parsed totals separately from unknown amounts. Independently check the results before delivery. Keep all customer data, acceptance and payment records outside this repository. Only count a paid delivery after acceptance and settlement.
