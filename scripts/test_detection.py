"""Test bank / account-type / card-number detection.

Run:  py scripts/test_detection.py
Checks the real Axis files plus a few synthetic credit-card statements.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from financer.detect import detect_statement  # noqa: E402

BASE = "920010011785354"
failures = 0


def check(name, buffer, filename, want_bank, want_type, want_ref):
    global failures
    det = detect_statement(buffer, filename)
    ok = (det.bank == want_bank and det.account_type == want_type and det.account_ref == want_ref)
    status = "ok  " if ok else "FAIL"
    if not ok:
        failures += 1
    print(f"{status} {name}: bank={det.bank!r} type={det.account_type!r} ref={det.account_ref!r}  -> {det.label}")
    if not ok:
        print(f"       expected bank={want_bank!r} type={want_type!r} ref={want_ref!r}")


# --- real Axis savings statement, all three formats ---
for ext in ("csv", "xls", "pdf"):
    f = ROOT / f"{BASE}.{ext}"
    if f.exists():
        check(f"Axis {ext.upper()}", f.read_bytes(), f.name, "Axis Bank", "Savings", "5354")
    else:
        print(f"skip  Axis {ext.upper()} (file not present)")


# --- synthetic credit-card CSVs ---
def cc_csv(preamble_lines):
    body = "\n".join(preamble_lines) + "\nDate,Description,Amount\n01/06/2026,SWIGGY ORDER,540.00\n"
    return body.encode("utf-8")


check(
    "HDFC credit card",
    cc_csv([
        "HDFC Bank Credit Card Statement",
        "Card Number: XXXX XXXX XXXX 1234",
        "Total Amount Due: 15,230.00",
        "Minimum Amount Due: 1,520.00",
        "Payment Due Date: 18/06/2026",
    ]),
    "hdfc_cc.csv", "HDFC Bank", "Credit Card", "1234",
)

check(
    "AU Small Finance credit card",
    cc_csv([
        "AU Small Finance Bank - Credit Card Statement",
        "Card No: 5412 XXXX XXXX 9911",
        "Total Dues 8,900.00",
        "Available Credit Limit: 91,100.00",
    ]),
    "au_cc.csv", "AU Small Finance Bank", "Credit Card", "9911",
)

print("\n" + ("ALL DETECTION CHECKS PASSED" if failures == 0 else f"{failures} CHECK(S) FAILED"))
sys.exit(1 if failures else 0)
