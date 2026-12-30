import unittest

import pandas as pd

from financial_data_automation.reconciliation import reconcile_amounts


class PairTests(unittest.TestCase):
    def setUp(self):
        self.src = pd.DataFrame({"transaction_id": ["A", "B"], "amount": [10, 20]})

    def test_offset(self):
        with self.assertRaisesRegex(ValueError, "pairs"):
            reconcile_amounts(self.src, self.src.assign(amount=[11, 19]), self.src[:0])

    def test_swap(self):
        with self.assertRaisesRegex(ValueError, "pairs"):
            reconcile_amounts(self.src, self.src.assign(amount=[20, 10]), self.src[:0])

    def test_duplicate_substitution(self):
        frame = self.src.assign(amount=[10, 10])
        with self.assertRaisesRegex(ValueError, "pairs"):
            reconcile_amounts(frame, frame[:1], frame[:1])

    def test_split_and_reorder(self):
        reconcile_amounts(self.src, self.src[1:], self.src[:1])

    def test_amount_only(self):
        frame = self.src[["amount"]]
        reconcile_amounts(frame, frame[::-1], frame[:0])

    def test_cleaned_whitespace(self):
        reconcile_amounts(self.src.assign(transaction_id=[" A ", "B"]), self.src, self.src[:0])
