"""SQLite storage layer.

One table, `transactions`, holds normalized rows. Amounts use the ledger
convention: NEGATIVE = money leaving an account (an expense), POSITIVE = money
coming in (income/refund/payment). `dedupe_hash` makes re-importing the same
statement a no-op.

Each row also records which institution it came from:
  bank          e.g. "Axis Bank", "HDFC Bank"
  account_type  "Savings" | "Credit Card" | "Other"
  account_ref   last 4 digits of the account / card (e.g. "5354")
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterable, Iterator

import pandas as pd

from .paths import DB_PATH, ensure_dirs

SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    txn_date     TEXT    NOT NULL,            -- ISO date (YYYY-MM-DD)
    description  TEXT    NOT NULL,            -- raw narration from the statement
    merchant     TEXT    NOT NULL,            -- cleaned merchant name
    amount       REAL    NOT NULL,            -- signed: negative = expense
    currency     TEXT    NOT NULL DEFAULT '',
    account      TEXT    NOT NULL DEFAULT '',  -- friendly label, e.g. "Axis Savings ••5354"
    bank         TEXT    NOT NULL DEFAULT '',
    account_type TEXT    NOT NULL DEFAULT '',
    account_ref  TEXT    NOT NULL DEFAULT '',
    category     TEXT    NOT NULL DEFAULT 'Uncategorized',
    source_file  TEXT    NOT NULL DEFAULT '',
    dedupe_hash  TEXT    NOT NULL UNIQUE,
    created_at   TEXT    NOT NULL DEFAULT (datetime('now'))
);
"""

# Indexes are created after _migrate() so they can reference columns that are
# added to older databases (e.g. bank, account_type).
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_txn_date ON transactions(txn_date);
CREATE INDEX IF NOT EXISTS idx_category ON transactions(category);
CREATE INDEX IF NOT EXISTS idx_merchant ON transactions(merchant);
CREATE INDEX IF NOT EXISTS idx_bank ON transactions(bank);
CREATE INDEX IF NOT EXISTS idx_account_type ON transactions(account_type);
"""

COLUMNS = [
    "txn_date",
    "description",
    "merchant",
    "amount",
    "currency",
    "account",
    "bank",
    "account_type",
    "account_ref",
    "category",
    "source_file",
    "dedupe_hash",
]

# Columns added after the first release; migrated onto existing databases.
_ADDED_COLUMNS = {
    "bank": "TEXT NOT NULL DEFAULT ''",
    "account_type": "TEXT NOT NULL DEFAULT ''",
    "account_ref": "TEXT NOT NULL DEFAULT ''",
}


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _migrate(conn: sqlite3.Connection) -> None:
    existing = {r["name"] for r in conn.execute("PRAGMA table_info(transactions)")}
    for col, ddl in _ADDED_COLUMNS.items():
        if col not in existing:
            conn.execute(f"ALTER TABLE transactions ADD COLUMN {col} {ddl}")


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)
        conn.executescript(INDEXES)


def insert_transactions(rows: Iterable[dict]) -> int:
    """Insert rows, skipping duplicates (by dedupe_hash). Returns count inserted."""
    init_db()
    inserted = 0
    placeholders = ", ".join(f":{c}" for c in COLUMNS)
    sql = f"INSERT OR IGNORE INTO transactions ({', '.join(COLUMNS)}) VALUES ({placeholders})"
    with connect() as conn:
        for row in rows:
            cur = conn.execute(sql, {c: row.get(c) for c in COLUMNS})
            inserted += cur.rowcount
    return inserted


def load_transactions() -> pd.DataFrame:
    """Return all transactions as a DataFrame with a parsed `txn_date` (datetime)."""
    init_db()
    with connect() as conn:
        df = pd.read_sql_query("SELECT * FROM transactions ORDER BY txn_date", conn)
    if not df.empty:
        df["txn_date"] = pd.to_datetime(df["txn_date"], errors="coerce")
        df["month"] = df["txn_date"].dt.to_period("M").astype(str)
        df["is_expense"] = df["amount"] < 0
        df["expense"] = df["amount"].where(df["amount"] < 0, 0.0).abs()
        df["income"] = df["amount"].where(df["amount"] > 0, 0.0)
        # Internal transfers (e.g. paying a credit-card bill from a bank account,
        # and the matching payment on the card) are not real spending or income —
        # zero them out so every analytic that sums expense/income skips them and
        # we don't double-count. The raw `amount` is left intact for display.
        from .categorize import is_excluded_category
        df["excluded"] = df["category"].map(is_excluded_category)
        df.loc[df["excluded"], ["expense", "income"]] = 0.0
        # Friendly fallbacks so grouping never shows blanks.
        df["bank"] = df["bank"].replace("", "Unknown bank")
        df["account_type"] = df["account_type"].replace("", "Other")
        df["account_ref"] = df["account_ref"].fillna("")
    return df


def update_category(txn_id: int, category: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE transactions SET category = ? WHERE id = ?", (category, txn_id))


def recategorize_all(categorizer) -> int:
    """Re-run the categorizer over every stored transaction. Returns rows changed."""
    init_db()
    changed = 0
    with connect() as conn:
        rows = conn.execute("SELECT id, merchant, description, amount FROM transactions").fetchall()
        for r in rows:
            new_cat = categorizer(r["merchant"], r["description"], r["amount"])
            cur = conn.execute(
                "UPDATE transactions SET category = ? WHERE id = ? AND category != ?",
                (new_cat, r["id"], new_cat),
            )
            changed += cur.rowcount
    return changed


def delete_by_source(source_file: str) -> int:
    with connect() as conn:
        cur = conn.execute("DELETE FROM transactions WHERE source_file = ?", (source_file,))
        return cur.rowcount


def clear_all() -> None:
    with connect() as conn:
        conn.execute("DELETE FROM transactions")


def list_sources() -> list[str]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT DISTINCT source_file FROM transactions ORDER BY source_file"
        ).fetchall()
    return [r["source_file"] for r in rows if r["source_file"]]


def list_banks() -> list[str]:
    with connect() as conn:
        rows = conn.execute("SELECT DISTINCT bank FROM transactions ORDER BY bank").fetchall()
    return [r["bank"] for r in rows if r["bank"]]
