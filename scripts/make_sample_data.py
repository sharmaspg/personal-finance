"""Generate realistic sample statements so you can explore the dashboard.

Creates two files in sample_data/:
  - credit_card.csv : single signed "Amount" column (charges positive)
  - bank_account.csv: separate Debit / Credit columns
covering several months, including recurring subscriptions.

Run:  py scripts/make_sample_data.py
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)
OUT = Path(__file__).resolve().parent.parent / "sample_data"
OUT.mkdir(exist_ok=True)

START = date(2026, 2, 1)
MONTHS = 5  # Feb–Jun 2026

# Recurring subscriptions: (merchant, amount, day-of-month)
SUBSCRIPTIONS = [
    ("NETFLIX.COM", 649, 5),
    ("Spotify P2345 Subscription", 119, 8),
    ("AMAZON PRIME MEMBERSHIP", 179, 12),
    ("Google One Storage", 130, 15),
    ("CULT FIT GYM MEMBERSHIP", 1499, 2),
]

# Variable everyday spend: (merchant template, min, max, approx count per month)
VARIABLE = [
    ("SWIGGY*ORDER {n} BANGALORE", 180, 720, 8),
    ("ZOMATO ORDER {n}", 220, 900, 5),
    ("UBER *TRIP {n}", 90, 460, 9),
    ("BIGBASKET ORDER {n}", 600, 2200, 3),
    ("AMAZON {n} RETAIL PURCHASE", 300, 4500, 4),
    ("STARBUCKS COFFEE {n}", 220, 480, 3),
    ("INDIAN OIL FUEL {n}", 1000, 3000, 2),
    ("PVR CINEMAS {n}", 300, 900, 1),
    ("APOLLO PHARMACY {n}", 150, 1200, 2),
    ("DMART RETAIL {n}", 500, 2600, 2),
]


def month_dates(base: date):
    days_in_month = ((base.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).day
    return days_in_month


def gen():
    cc_rows = []   # credit card: Date, Description, Amount (charges positive)
    bank_rows = []  # bank: Date, Description, Debit, Credit

    month = START
    ref = 1000
    for _ in range(MONTHS):
        dim = month_dates(month)

        # Salary credit on the 1st (bank account).
        bank_rows.append((month.replace(day=1), "ACME CORP SALARY CREDIT", "", 185000))

        # Subscriptions on the credit card.
        for merch, amt, dom in SUBSCRIPTIONS:
            d = month.replace(day=min(dom, dim))
            cc_rows.append((d, merch, amt))

        # Variable spend split across both accounts.
        for tmpl, lo, hi, cnt in VARIABLE:
            for _ in range(cnt):
                ref += 1
                day = random.randint(1, dim)
                d = month.replace(day=day)
                amt = random.randint(lo, hi)
                desc = tmpl.format(n=ref)
                if random.random() < 0.6:
                    cc_rows.append((d, desc, amt))
                else:
                    bank_rows.append((d, desc, amt, ""))

        # A monthly rent debit + electricity bill on the bank account.
        bank_rows.append((month.replace(day=3), "NEFT RENT PAYMENT LANDLORD", 32000, ""))
        bank_rows.append((month.replace(day=18), "BESCOM ELECTRICITY BILL", random.randint(900, 2600), ""))

        # advance a month
        month = (month.replace(day=28) + timedelta(days=7)).replace(day=1)

    cc_rows.sort(key=lambda r: r[0])
    bank_rows.sort(key=lambda r: r[0])

    with open(OUT / "credit_card.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Date", "Description", "Amount"])
        for d, desc, amt in cc_rows:
            w.writerow([d.strftime("%d/%m/%Y"), desc, amt])

    with open(OUT / "bank_account.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Date", "Description", "Debit", "Credit"])
        for row in bank_rows:
            d, desc = row[0], row[1]
            debit = row[2] if len(row) > 2 else ""
            credit = row[3] if len(row) > 3 else ""
            w.writerow([d.strftime("%d/%m/%Y"), desc, debit, credit])

    print(f"Wrote {len(cc_rows)} credit-card and {len(bank_rows)} bank rows to {OUT}")


if __name__ == "__main__":
    gen()
