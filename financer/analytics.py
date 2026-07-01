"""Summaries, breakdowns and trends computed over the transactions DataFrame.

All functions expect the DataFrame returned by `db.load_transactions()`, which
has helper columns `month`, `expense` (positive magnitude of outflows) and
`income`. "Expenses" everywhere means money out (amount < 0).
"""
from __future__ import annotations

import pandas as pd


def available_months(df: pd.DataFrame) -> list[str]:
    if df.empty:
        return []
    return sorted(df["month"].dropna().unique().tolist())


def _filter_month(df: pd.DataFrame, month: str | None) -> pd.DataFrame:
    if month and month != "All":
        return df[df["month"] == month]
    return df


def summary(df: pd.DataFrame, month: str | None = None) -> dict:
    sub = _filter_month(df, month)
    total_expense = float(sub["expense"].sum())
    total_income = float(sub["income"].sum())
    n_txn = int((sub["expense"] > 0).sum())
    return {
        "total_expense": total_expense,
        "total_income": total_income,
        "net": total_income - total_expense,
        "num_transactions": n_txn,
        "avg_transaction": total_expense / n_txn if n_txn else 0.0,
        "num_categories": int(sub.loc[sub["expense"] > 0, "category"].nunique()),
    }


def monthly_totals(df: pd.DataFrame) -> pd.DataFrame:
    """Expense, income and net per month."""
    if df.empty:
        return pd.DataFrame(columns=["month", "expense", "income", "net"])
    g = df.groupby("month").agg(expense=("expense", "sum"), income=("income", "sum")).reset_index()
    g["net"] = g["income"] - g["expense"]
    return g.sort_values("month").reset_index(drop=True)


def category_breakdown(df: pd.DataFrame, month: str | None = None) -> pd.DataFrame:
    """Expense total per category (descending), with share of total."""
    sub = _filter_month(df, month)
    sub = sub[sub["expense"] > 0]
    if sub.empty:
        return pd.DataFrame(columns=["category", "amount", "share"])
    g = sub.groupby("category")["expense"].sum().reset_index(name="amount")
    g = g.sort_values("amount", ascending=False).reset_index(drop=True)
    total = g["amount"].sum()
    g["share"] = g["amount"] / total if total else 0.0
    return g


def category_transactions(df: pd.DataFrame, category: str, month: str | None = None) -> pd.DataFrame:
    """All expense transactions in one category (for click-to-drill-down)."""
    sub = _filter_month(df, month)
    sub = sub[(sub["category"] == category) & (sub["expense"] > 0)]
    cols = ["txn_date", "merchant", "expense", "account", "description"]
    if sub.empty:
        return pd.DataFrame(columns=["txn_date", "merchant", "amount", "account", "description"])
    out = sub.sort_values("expense", ascending=False)[cols].reset_index(drop=True)
    return out.rename(columns={"expense": "amount"})


def top_expenses(df: pd.DataFrame, month: str | None = None, n: int = 10) -> pd.DataFrame:
    """The single largest individual expense transactions."""
    sub = _filter_month(df, month)
    sub = sub[sub["expense"] > 0]
    cols = ["id", "txn_date", "merchant", "category", "expense", "account", "description"]
    if sub.empty:
        return pd.DataFrame(columns=cols)
    out = sub.sort_values("expense", ascending=False).head(n)[cols].reset_index(drop=True)
    return out.rename(columns={"expense": "amount"})


def top_merchants(df: pd.DataFrame, month: str | None = None, n: int = 10) -> pd.DataFrame:
    """Merchants you spent the most at (summed)."""
    sub = _filter_month(df, month)
    sub = sub[sub["expense"] > 0]
    if sub.empty:
        return pd.DataFrame(columns=["merchant", "category", "amount", "count"])
    g = (
        sub.groupby("merchant")
        .agg(
            amount=("expense", "sum"),
            count=("expense", "size"),
            # A merchant can span categories; show the most common one.
            category=("category", lambda c: c.mode().iat[0] if not c.mode().empty else ""),
        )
        .reset_index()
        .sort_values("amount", ascending=False)
        .head(n)
        .reset_index(drop=True)
    )
    return g[["merchant", "category", "amount", "count"]]


def category_trend(df: pd.DataFrame) -> pd.DataFrame:
    """Month x category matrix of expense totals (months as rows)."""
    sub = df[df["expense"] > 0]
    if sub.empty:
        return pd.DataFrame()
    pivot = sub.pivot_table(
        index="month", columns="category", values="expense", aggfunc="sum", fill_value=0.0
    )
    return pivot.sort_index()


def dimension_totals(df: pd.DataFrame, dim: str, month: str | None = None) -> pd.DataFrame:
    """Expense total per value of a dimension column (e.g. bank, account_type)."""
    sub = _filter_month(df, month)
    sub = sub[sub["expense"] > 0]
    if sub.empty or dim not in sub.columns:
        return pd.DataFrame(columns=[dim, "amount", "count", "share"])
    g = (
        sub.groupby(dim)
        .agg(amount=("expense", "sum"), count=("expense", "size"))
        .reset_index()
        .sort_values("amount", ascending=False)
        .reset_index(drop=True)
    )
    total = g["amount"].sum()
    g["share"] = g["amount"] / total if total else 0.0
    return g


def category_by_dimension(df: pd.DataFrame, dim: str, month: str | None = None) -> pd.DataFrame:
    """Long-form (dim, category, amount) of expenses — ready for a grouped/stacked bar."""
    sub = _filter_month(df, month)
    sub = sub[sub["expense"] > 0]
    if sub.empty or dim not in sub.columns:
        return pd.DataFrame(columns=[dim, "category", "amount"])
    g = sub.groupby([dim, "category"])["expense"].sum().reset_index(name="amount")
    return g.sort_values("amount", ascending=False).reset_index(drop=True)


def account_table(df: pd.DataFrame, month: str | None = None) -> pd.DataFrame:
    """One row per account: bank, type, card/acct ref, spend, income, txns."""
    sub = _filter_month(df, month)
    if sub.empty:
        return pd.DataFrame(columns=["bank", "account_type", "account_ref", "account",
                                     "expense", "income", "count"])
    g = (
        sub.groupby(["bank", "account_type", "account_ref", "account"])
        .agg(expense=("expense", "sum"), income=("income", "sum"), count=("amount", "size"))
        .reset_index()
        .sort_values("expense", ascending=False)
        .reset_index(drop=True)
    )
    return g


def month_over_month(df: pd.DataFrame) -> pd.DataFrame:
    """Per-month expense with % change vs the previous month."""
    mt = monthly_totals(df)[["month", "expense"]].copy()
    if mt.empty:
        return mt
    mt["change"] = mt["expense"].diff()
    mt["change_pct"] = mt["expense"].pct_change() * 100
    return mt
