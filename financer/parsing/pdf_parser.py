"""Extract transactions from PDF statements.

Primary strategy: pdfplumber's table extraction, which usually recovers the
real columns (date / description / debit / credit) — these are then run through
the same normalizer as CSV/Excel. If no usable table is found we fall back to a
line-by-line regex heuristic.

Always preview the result before importing.
"""
from __future__ import annotations

import io
import re

import pandas as pd

from .csv_parser import (
    _looks_like_header,
    detect_mapping,
    normalize_tabular,
    parse_amount,
)


def _clean_cell(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _extract_table_rows(buffer: bytes) -> list[list[str]]:
    import pdfplumber

    rows: list[list[str]] = []
    with pdfplumber.open(io.BytesIO(buffer)) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables() or []:
                for raw in table:
                    rows.append([_clean_cell(c) for c in raw])
    return rows


def _table_to_standard(buffer: bytes) -> pd.DataFrame | None:
    """Try to build the standard frame from extracted tables. None if not possible."""
    rows = _extract_table_rows(buffer)
    if not rows:
        return None

    hdr_idx = next((i for i, r in enumerate(rows) if _looks_like_header(r)), None)
    if hdr_idx is None:
        return None

    header = [c or f"col{i}" for i, c in enumerate(rows[hdr_idx])]
    ncol = len(header)
    data = [
        r for i, r in enumerate(rows)
        if i != hdr_idx and len(r) == ncol and not _looks_like_header(r)
    ]
    if not data:
        return None

    df = pd.DataFrame(data, columns=header)
    mapping = detect_mapping(df)
    has_amount = mapping.get("amount") or (mapping.get("debit") and mapping.get("credit"))
    if not mapping.get("date") or not mapping.get("description") or not has_amount:
        return None

    try:
        return normalize_tabular(df, mapping)
    except ValueError:
        return None


# --- text-line fallback ---------------------------------------------------

_AMOUNT_RE = re.compile(r"(?P<num>\d[\d,]*\.\d{2})\s*(?P<drcr>cr|dr)?", re.IGNORECASE)
# Some statements (e.g. Tata Neu / HDFC credit cards) put a "HH:MM" time right
# after the date, and a stray currency glyph (₹ often extracts as "C") before the
# amount; strip both so the merchant text stays clean.
_TIME_PREFIX = re.compile(r"^\s*\|?\s*\d{1,2}:\d{2}\b")
_TRAIL_CCY = re.compile(r"\s+(?:[C₹]|Rs\.?)\s*$", re.IGNORECASE)
_DATE_PATTERNS = [
    (re.compile(r"^\s*(\d{2}[/-]\d{2}[/-]\d{4})"), ["%d/%m/%Y", "%d-%m-%Y", "%m/%d/%Y", "%m-%d-%Y"]),
    (re.compile(r"^\s*(\d{4}[/-]\d{2}[/-]\d{2})"), ["%Y-%m-%d", "%Y/%m/%d"]),
    (re.compile(r"^\s*(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4})"), ["%d %b %Y", "%d %B %Y", "%d %b %y"]),
    (re.compile(r"^\s*(\d{1,2}[-/][A-Za-z]{3}[-/]\d{2,4})"), ["%d-%b-%Y", "%d/%b/%Y", "%d-%b-%y"]),
]


def _extract_lines(buffer: bytes) -> list[str]:
    import pdfplumber

    lines: list[str] = []
    with pdfplumber.open(io.BytesIO(buffer)) as pdf:
        for page in pdf.pages:
            lines.extend((page.extract_text() or "").split("\n"))
    return lines


def _parse_date(token: str):
    for _, fmts in _DATE_PATTERNS:
        for fmt in fmts:
            try:
                return pd.to_datetime(token, format=fmt)
            except (ValueError, TypeError):
                continue
    return pd.to_datetime(token, errors="coerce", dayfirst=True)


def _textline_standard(buffer: bytes, default_sign: str) -> pd.DataFrame:
    rows: list[dict] = []
    for line in _extract_lines(buffer):
        line = line.strip()
        if not line:
            continue
        date_token, rest = None, line
        for pat, _ in _DATE_PATTERNS:
            m = pat.match(line)
            if m:
                date_token = m.group(1)
                rest = line[m.end():].strip()
                break
        if not date_token:
            continue
        matches = list(_AMOUNT_RE.finditer(rest))
        if not matches:
            continue
        # The transaction amount is the last number on the line (anything after
        # it — running balance, points, stray glyphs — is not the amount).
        am = matches[-1]
        amount = parse_amount(am.group("num"))
        drcr = (am.group("drcr") or "").lower()
        description = rest[: am.start()]
        description = _TIME_PREFIX.sub("", description)
        description = _TRAIL_CCY.sub("", description).strip(" .:-\t|")
        txn_date = _parse_date(date_token)
        if not description or pd.isna(txn_date):
            continue
        if drcr == "cr":
            signed = abs(amount)
        elif drcr == "dr":
            signed = -abs(amount)
        else:
            signed = abs(amount) if default_sign == "income" else -abs(amount)
        rows.append({"txn_date": txn_date, "description": description, "amount": signed})

    df = pd.DataFrame(rows, columns=["txn_date", "description", "amount"])
    if not df.empty:
        df = df[df["amount"] != 0.0].reset_index(drop=True)
    return df


def parse_pdf(buffer: bytes, default_sign: str = "expense") -> pd.DataFrame:
    """Extract transactions from a PDF into the standard (txn_date, description, amount) frame.

    default_sign only affects the text-line fallback for amounts with no Cr/Dr marker.
    """
    table_df = _table_to_standard(buffer)
    if table_df is not None and not table_df.empty:
        return table_df
    return _textline_standard(buffer, default_sign)
