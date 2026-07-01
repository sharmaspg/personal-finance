"""Read CSV/Excel statements and normalize them to a standard shape.

Real-world statements often have a block of account-holder info *above* the
actual transaction header and a block of disclaimers *below* the last
transaction. We auto-detect the real header row, then map columns to:
    txn_date     (datetime64)
    description  (str)
    amount       (float, signed: negative = expense / money out)
"""
from __future__ import annotations

import csv as _csv
import io
import re
from typing import Optional

import pandas as pd

# --- header auto-detection ------------------------------------------------

_DATE_HEADERS = ["date", "txn date", "tran date", "transaction date", "value date",
                 "posting date", "trans date"]
_DESC_HEADERS = ["description", "narration", "particulars", "details", "transaction details",
                 "remarks", "merchant", "name", "memo"]
_AMOUNT_HEADERS = ["amount", "amount (inr)", "amount(inr)", "transaction amount", "value"]
_DEBIT_HEADERS = ["debit", "withdrawal", "withdrawal amt", "withdrawal amount", "dr", "money out",
                  "paid out", "debit amount"]
_CREDIT_HEADERS = ["credit", "deposit", "deposit amt", "deposit amount", "cr", "money in",
                   "paid in", "credit amount"]
# A single column that flags each row as a debit or credit (rather than two
# numeric columns). Pairs with a single amount column to set the sign.
_DC_INDICATOR_HEADERS = ["debit/credit", "credit/debit", "debit / credit", "credit / debit",
                         "dr/cr", "cr/dr", "drcr", "transaction type", "txn type"]
_DC_FLAG_VALUES = {"debit", "credit", "dr", "cr", "d", "c"}


def _match(headers: list[str], candidates: list[str]) -> Optional[str]:
    lower = {str(h).strip().lower(): h for h in headers}
    # Exact match first.
    for cand in candidates:
        if cand in lower:
            return lower[cand]
    # Then substring — but skip very short tokens (dr/cr) to avoid matching
    # them inside unrelated words like "address".
    for cand in candidates:
        if len(cand) <= 2:
            continue
        for low, orig in lower.items():
            if cand in low:
                return orig
    return None


def _looks_like_header(cells: list) -> bool:
    """True if a row of cells looks like the transaction table's header."""
    low = [str(c).strip().lower() for c in cells if c is not None and str(c).strip()]
    if len(low) < 3:
        return False
    has_date = _match(low, _DATE_HEADERS) is not None
    has_desc = _match(low, _DESC_HEADERS) is not None
    has_amount = (
        _match(low, _AMOUNT_HEADERS) is not None
        or _match(low, _DEBIT_HEADERS) is not None
        or _match(low, _CREDIT_HEADERS) is not None
    )
    return has_date and has_desc and has_amount


def _detect_dc_indicator(df: pd.DataFrame) -> Optional[str]:
    """A column whose values are mostly debit/credit flags (not numbers)."""
    for col in df.columns:
        vals = df[col].dropna().astype(str).str.strip().str.lower()
        vals = vals[vals != ""]
        if len(vals) and vals.isin(_DC_FLAG_VALUES).mean() >= 0.8:
            return col
    return None


def detect_mapping(df: pd.DataFrame) -> dict:
    """Best-effort guess of which columns hold date/description/amount."""
    headers = [str(h) for h in df.columns]
    amount = _match(headers, _AMOUNT_HEADERS)
    debit = _match(headers, _DEBIT_HEADERS)
    credit = _match(headers, _CREDIT_HEADERS)
    dc_indicator = _match(headers, _DC_INDICATOR_HEADERS) or _detect_dc_indicator(df)

    # A single column matching BOTH debit and credit (e.g. "Debit/Credit") is a
    # flag column, not two numeric columns.
    if debit and debit == credit:
        dc_indicator = dc_indicator or debit
        debit = credit = None
    # Never treat the flag column as a numeric debit/credit column.
    if dc_indicator:
        debit = None if debit == dc_indicator else debit
        credit = None if credit == dc_indicator else credit

    return {
        "date": _match(headers, _DATE_HEADERS),
        "description": _match(headers, _DESC_HEADERS),
        "amount": amount,
        "debit": debit,
        "credit": credit,
        "dc_indicator": dc_indicator,
        "sign": "credit_positive",
    }


# --- value parsing --------------------------------------------------------

_NUM_RE = re.compile(r"[-+]?[\d,]*\.?\d+")


def parse_amount(value) -> float:
    """Parse messy money strings: '1,234.56', '(1,200)', '₹500 Dr', '-30.00 CR'."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s:
        return 0.0
    negative = False
    low = s.lower()
    if "(" in s and ")" in s:           # accounting negatives
        negative = True
    if low.endswith("dr") or " dr" in low:
        negative = True                  # debit suffix => money out
    cr = low.endswith("cr") or " cr" in low
    s = s.replace(",", "")
    m = _NUM_RE.search(s)
    if not m:
        return 0.0
    num = float(m.group())
    if negative:
        num = -abs(num)
    if cr:
        num = abs(num)
    return num


def _parse_dates(series: pd.Series, date_format: Optional[str]) -> pd.Series:
    if date_format:
        return pd.to_datetime(series, format=date_format, errors="coerce")
    # Try both day-first and month-first; keep whichever parses more values.
    # (DD-MM-YYYY vs MM-DD-YYYY is otherwise silently ambiguous for days <= 12.)
    # On a tie, prefer day-first: this app targets Indian bank statements, which
    # use DD/MM/YYYY. Month-first wins only if it parses strictly more rows
    # (i.e. genuine MM/DD data where some day-first reads fail).
    month_first = pd.to_datetime(series, errors="coerce", dayfirst=False)
    day_first = pd.to_datetime(series, errors="coerce", dayfirst=True)
    if month_first.isna().sum() < day_first.isna().sum():
        return month_first
    return day_first


# --- reading --------------------------------------------------------------

def _decode(buffer: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return buffer.decode(enc)
        except UnicodeDecodeError:
            continue
    return buffer.decode("utf-8", errors="replace")


def _find_header_index_csv(text: str) -> int:
    """Index of the line that holds the real transaction header (0 if none found)."""
    reader = _csv.reader(io.StringIO(text))
    for i, row in enumerate(reader):
        if _looks_like_header(row):
            return i
    return 0


def _find_header_index_rows(rows: list[list]) -> int:
    for i, row in enumerate(rows):
        if _looks_like_header(row):
            return i
    return 0


def read_table(buffer: bytes, filename: str) -> pd.DataFrame:
    """Read raw CSV/Excel bytes into a DataFrame, skipping any preamble rows."""
    name = filename.lower()
    if name.endswith((".xlsx", ".xls")):
        raw = pd.read_excel(io.BytesIO(buffer), header=None, dtype=str)
        hdr = _find_header_index_rows(raw.values.tolist())
        df = pd.read_excel(io.BytesIO(buffer), header=hdr, dtype=str)
        return df.dropna(axis=1, how="all")

    text = _decode(buffer)
    hdr = _find_header_index_csv(text)
    df = pd.read_csv(
        io.StringIO(text),
        skiprows=hdr,
        dtype=str,
        skip_blank_lines=True,
        on_bad_lines="skip",
        engine="python",
    )
    return df.dropna(axis=1, how="all")


def normalize_tabular(df: pd.DataFrame, mapping: dict) -> pd.DataFrame:
    """Apply a column mapping and return the standard (txn_date, description, amount) frame."""
    date_col = mapping.get("date")
    desc_col = mapping.get("description")
    amount_col = mapping.get("amount")
    debit_col = mapping.get("debit")
    credit_col = mapping.get("credit")
    dc_col = mapping.get("dc_indicator")
    sign = mapping.get("sign", "credit_positive")
    date_format = mapping.get("date_format")

    if not date_col or date_col not in df.columns:
        raise ValueError("Could not find a date column. Set one in the column mapping.")
    if not desc_col or desc_col not in df.columns:
        raise ValueError("Could not find a description column. Set one in the column mapping.")

    out = pd.DataFrame()
    out["txn_date"] = _parse_dates(df[date_col], date_format)
    out["description"] = df[desc_col].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()

    have_debit_credit = (
        debit_col and credit_col and debit_col in df.columns and credit_col in df.columns
    )
    if have_debit_credit:
        debit = df[debit_col].map(parse_amount).abs()
        credit = df[credit_col].map(parse_amount).abs()
        out["amount"] = credit - debit          # money in positive, money out negative
    elif amount_col and amount_col in df.columns and dc_col and dc_col in df.columns:
        # Single amount column + a Debit/Credit flag column: the flag sets the sign.
        magnitude = df[amount_col].map(parse_amount).abs()
        is_debit = df[dc_col].astype(str).str.strip().str.lower().str.startswith("d")
        out["amount"] = magnitude.where(~is_debit, -magnitude)   # debit => money out
    elif amount_col and amount_col in df.columns:
        amt = df[amount_col].map(parse_amount)
        out["amount"] = -amt if sign == "debit_positive" else amt
    else:
        raise ValueError(
            "Could not find an amount column (or debit/credit pair). Set it in the column mapping."
        )

    out = out.dropna(subset=["txn_date"])
    out = out[out["amount"] != 0.0]
    out = out[out["description"].str.len() > 0]
    return out.reset_index(drop=True)
