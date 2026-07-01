"""Detect recurring expenses (subscriptions, EMIs, regular bills).

Heuristic: group expenses by a loose merchant key, then flag a merchant as
recurring if it charges across several distinct months with a roughly stable
amount. We report the typical amount, cadence and an estimated monthly cost.
"""
from __future__ import annotations

import pandas as pd

from .normalize import merchant_key


def detect_recurring(
    df: pd.DataFrame,
    min_occurrences: int = 3,
    amount_tolerance: float = 0.25,
) -> pd.DataFrame:
    """Return likely recurring charges, most-expensive (annualized) first.

    min_occurrences: how many separate months a merchant must appear in.
    amount_tolerance: max coefficient of variation in amount to still count as
                      "stable" (0.25 = amounts within ~25% of each other).
    """
    cols = [
        "merchant", "category", "typical_amount", "occurrences", "months",
        "avg_interval_days", "cadence", "first_seen", "last_seen",
        "monthly_estimate", "total_spent",
    ]
    expenses = df[df["expense"] > 0].copy()
    if expenses.empty:
        return pd.DataFrame(columns=cols)

    expenses["key"] = expenses["merchant"].map(merchant_key)
    expenses = expenses[expenses["key"].str.len() > 0]

    results: list[dict] = []
    for key, grp in expenses.groupby("key"):
        grp = grp.sort_values("txn_date")
        n_months = grp["month"].nunique()
        if n_months < min_occurrences:
            continue

        amounts = grp["expense"]
        mean_amt = float(amounts.mean())
        if mean_amt <= 0:
            continue
        cov = float(amounts.std(ddof=0)) / mean_amt if mean_amt else 1.0
        if cov > amount_tolerance:
            continue  # amounts too erratic to be a fixed subscription

        dates = grp["txn_date"].sort_values()
        intervals = dates.diff().dropna().dt.days
        avg_interval = float(intervals.mean()) if not intervals.empty else float("nan")
        cadence = _cadence_label(avg_interval)
        monthly_estimate = _monthly_estimate(mean_amt, avg_interval)

        # Use the most common readable merchant name in the group as the label.
        label = grp["merchant"].mode().iat[0] if not grp["merchant"].mode().empty else key.title()
        category = grp["category"].mode().iat[0] if not grp["category"].mode().empty else "Uncategorized"

        results.append(
            {
                "merchant": label,
                "category": category,
                "typical_amount": round(mean_amt, 2),
                "occurrences": int(len(grp)),
                "months": int(n_months),
                "avg_interval_days": round(avg_interval, 1) if avg_interval == avg_interval else None,
                "cadence": cadence,
                "first_seen": dates.iloc[0].date().isoformat(),
                "last_seen": dates.iloc[-1].date().isoformat(),
                "monthly_estimate": round(monthly_estimate, 2),
                "total_spent": round(float(amounts.sum()), 2),
            }
        )

    out = pd.DataFrame(results, columns=cols)
    if not out.empty:
        out = out.sort_values("monthly_estimate", ascending=False).reset_index(drop=True)
    return out


def _cadence_label(avg_interval_days: float) -> str:
    if avg_interval_days != avg_interval_days:  # NaN
        return "irregular"
    if avg_interval_days <= 9:
        return "weekly"
    if avg_interval_days <= 20:
        return "fortnightly"
    if avg_interval_days <= 45:
        return "monthly"
    if avg_interval_days <= 100:
        return "quarterly"
    if avg_interval_days <= 200:
        return "half-yearly"
    return "yearly"


def _monthly_estimate(mean_amt: float, avg_interval_days: float) -> float:
    """Normalize a charge to an estimated monthly cost based on its cadence."""
    if avg_interval_days != avg_interval_days or avg_interval_days <= 0:
        return mean_amt
    return mean_amt * (30.0 / avg_interval_days)
