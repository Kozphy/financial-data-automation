"""Optional independent arithmetic comparison. Requires Python 3.13+ and numpy-financial 1.1.0."""
import sys
from decimal import Decimal
from importlib.metadata import version

if sys.version_info < (3, 13):
    raise SystemExit("BLOCKED: reference check requires Python 3.13+")
if version("numpy-financial") != "1.1.0":
    raise SystemExit("BLOCKED: reference check expects numpy-financial 1.1.0")
import numpy_financial as npf

for rate in (Decimal("0"), Decimal("0.03")):
    balance = Decimal(0)
    for _ in range(300):
        balance = balance * (1 + rate / 12) + 24000
    actual = Decimal(str(npf.fv(float(rate / 12), 300, -24000, 0, when="end")))
    if not actual.is_finite() or abs(actual - balance) > Decimal("0.01"):
        raise ValueError((actual, balance))
    print("PASS", rate, balance.quantize(Decimal(".01")))
