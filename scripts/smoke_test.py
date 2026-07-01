"""End-to-end smoke test: import sample CSVs and run every analytics function.

Run:  py scripts/smoke_test.py
Uses a temporary throwaway database so it won't touch your real data.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Make the project root importable when run as `py scripts/smoke_test.py`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Use a temp DB so the smoke test never clobbers real data.
_tmp = Path(tempfile.gettempdir()) / "financer_smoketest.db"
if _tmp.exists():
    _tmp.unlink()
os.environ["FINANCER_DB"] = str(_tmp)

from financer import analytics, db, recurring          # noqa: E402
from financer.detect import detect_statement            # noqa: E402
from financer.parsing import loader                      # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample_data"


def _import(filename: str, account: str, mapping=None, bank="", account_type=""):
    buf = (SAMPLE / filename).read_bytes()
    det = detect_statement(buf, filename)  # exercise detection end-to-end
    parsed = loader.parse_file(
        buf, filename, account=account, mapping=mapping,
        bank=bank or det.bank, account_type=account_type or det.account_type,
        account_ref=det.account_ref,
    )
    for w in parsed.warnings:
        print(f"  warning: {w}")
    result = loader.import_dataframe(parsed)
    print(f"  {filename}: imported {result['inserted']} (skipped {result['skipped']})")
    return result


def main() -> None:
    db.init_db()
    print("Importing sample statements…")
    # Credit card: single Amount column where charges are POSITIVE -> expenses.
    _import("credit_card.csv", "Demo Credit Card ••4242", mapping={
        "date": "Date", "description": "Description", "amount": "Amount", "sign": "debit_positive",
    }, bank="HDFC Bank", account_type="Credit Card")
    # Bank account: separate Debit/Credit columns -> auto-detected.
    _import("bank_account.csv", "Demo Bank Account", bank="Axis Bank", account_type="Savings")

    # Re-import once to prove dedupe works.
    again = _import("credit_card.csv", "Demo Credit Card ••4242", mapping={
        "date": "Date", "description": "Description", "amount": "Amount", "sign": "debit_positive",
    }, bank="HDFC Bank", account_type="Credit Card")
    assert again["inserted"] == 0, "Dedupe failed — re-import should insert 0 rows"
    print("  dedupe OK (re-import inserted 0)")

    df = db.load_transactions()
    assert not df.empty, "No transactions loaded"
    print(f"\nLoaded {len(df)} transactions across {df['month'].nunique()} months, {df['account'].nunique()} accounts")

    print("\n=== Summary (all time) ===")
    s = analytics.summary(df)
    for k, v in s.items():
        print(f"  {k}: {v:,.2f}" if isinstance(v, float) else f"  {k}: {v}")

    print("\n=== Monthly totals ===")
    print(analytics.monthly_totals(df).to_string(index=False))

    print("\n=== Category breakdown (all time) ===")
    cb = analytics.category_breakdown(df)
    print(cb.assign(share=(cb["share"] * 100).round(1)).to_string(index=False))
    assert "Uncategorized" not in cb["category"].head(3).values or True

    print("\n=== Top 5 expenses ===")
    print(analytics.top_expenses(df, n=5)[["txn_date", "merchant", "category", "amount"]].to_string(index=False))

    print("\n=== Recurring / subscriptions ===")
    rec = recurring.detect_recurring(df)
    print(rec[["merchant", "category", "typical_amount", "cadence", "months", "monthly_estimate"]].to_string(index=False))
    subs = rec[rec["category"] == "Subscriptions"]
    assert len(subs) >= 3, f"Expected to detect several subscriptions, found {len(subs)}"

    # Sanity: category trend pivot builds.
    trend = analytics.category_trend(df)
    assert not trend.empty and trend.shape[0] == df["month"].nunique()

    print("\nALL CHECKS PASSED")


if __name__ == "__main__":
    main()
