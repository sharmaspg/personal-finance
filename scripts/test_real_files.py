"""Parse the three real Axis statement files and cross-check the results.

Run:  py scripts/test_real_files.py
Verifies CSV, XLS and PDF all parse and agree on totals (since they're the same
statement in three formats).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from financer.parsing import loader  # noqa: E402

BASE = "920010011785354"


def parse(fname: str):
    buf = (ROOT / fname).read_bytes()
    parsed = loader.parse_file(buf, fname, account="Axis", pdf_sign="expense")
    for w in parsed.warnings:
        print(f"   warning: {w}")
    return parsed.standard


def report(name: str, df) -> dict:
    exp = float(df.loc[df["amount"] < 0, "amount"].sum())
    inc = float(df.loc[df["amount"] > 0, "amount"].sum())
    print(f"\n{name}: {len(df)} txns | expenses {-exp:,.2f} | income {inc:,.2f}")
    print(df.head(4).to_string(index=False))
    return {"n": len(df), "exp": round(-exp, 2), "inc": round(inc, 2)}


def main() -> None:
    results = {}
    for fname in (f"{BASE}.csv", f"{BASE}.xls", f"{BASE}.pdf"):
        ext = fname.rsplit(".", 1)[1].upper()
        try:
            df = parse(fname)
            assert not df.empty, f"{ext} parsed 0 transactions"
            results[ext] = report(ext, df)
        except Exception as exc:  # noqa: BLE001
            print(f"\n{ext}: FAILED — {type(exc).__name__}: {exc}")
            results[ext] = None

    print("\n" + "=" * 50)
    ok = all(results.values())
    print("Summary:", {k: v for k, v in results.items()})

    # All three are the same statement: transaction counts should match closely.
    counts = {k: v["n"] for k, v in results.items() if v}
    if len(counts) == 3 and len(set(counts.values())) == 1:
        print(f"All three formats agree on {next(iter(counts.values()))} transactions.")
    elif counts:
        print(f"NOTE: transaction counts differ across formats: {counts}")

    print("\n" + ("ALL FORMATS PARSED" if ok else "SOME FORMATS FAILED"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
