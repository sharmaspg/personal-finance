"""Import pipeline: raw file -> normalized rows -> categorized -> SQLite.

The Streamlit upload page uses these in two steps:
  1. `read_tabular` / `detect_mapping`  -> let the user preview & confirm columns
  2. `parse_file` -> `import_dataframe`  -> write to the database
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
import yaml

from .. import db
from ..categorize import categorize
from ..normalize import clean_merchant, dedupe_hash
from ..paths import SOURCES_FILE
from .csv_parser import detect_mapping, normalize_tabular, read_table
from .pdf_parser import parse_pdf


@dataclass
class ParsedStatement:
    """Normalized transactions ready to import."""
    standard: pd.DataFrame                 # columns: txn_date, description, amount
    account: str
    source_file: str
    bank: str = ""
    account_type: str = ""
    account_ref: str = ""
    warnings: list[str] = field(default_factory=list)


def load_presets() -> dict:
    if not SOURCES_FILE.exists():
        return {}
    with open(SOURCES_FILE, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data.get("presets", {})


def read_tabular(buffer: bytes, filename: str) -> pd.DataFrame:
    """Raw CSV/Excel read for previewing and column mapping."""
    return read_table(buffer, filename)


def parse_file(
    buffer: bytes,
    filename: str,
    account: str,
    mapping: dict | None = None,
    pdf_sign: str = "expense",
    bank: str = "",
    account_type: str = "",
    account_ref: str = "",
) -> ParsedStatement:
    """Parse a CSV/Excel/PDF file into normalized transactions."""
    name = filename.lower()
    warnings: list[str] = []

    if name.endswith(".pdf"):
        standard = parse_pdf(buffer, default_sign=pdf_sign)
        if standard.empty:
            warnings.append(
                "No transactions detected in this PDF. The layout may be unusual — "
                "try exporting a CSV from your bank instead."
            )
    else:
        raw = read_table(buffer, filename)
        used = mapping or detect_mapping(raw)
        missing = []
        if not used.get("date"):
            missing.append("date")
        if not used.get("description"):
            missing.append("description")
        if not used.get("amount") and not (used.get("debit") and used.get("credit")):
            missing.append("amount")
        if missing:
            warnings.append(
                "Could not auto-detect column(s): " + ", ".join(missing)
                + ". Adjust the column mapping below."
            )
            standard = pd.DataFrame(columns=["txn_date", "description", "amount"])
        else:
            standard = normalize_tabular(raw, used)

    return ParsedStatement(
        standard=standard,
        account=account,
        source_file=filename,
        bank=bank,
        account_type=account_type,
        account_ref=account_ref,
        warnings=warnings,
    )


def to_records(parsed: ParsedStatement) -> list[dict]:
    """Turn a ParsedStatement into DB-ready rows (merchant + category + hash filled in)."""
    records: list[dict] = []
    for _, row in parsed.standard.iterrows():
        txn_date = pd.to_datetime(row["txn_date"])
        date_str = txn_date.strftime("%Y-%m-%d")
        description = str(row["description"]).strip()
        amount = float(row["amount"])
        merchant = clean_merchant(description)
        records.append(
            {
                "txn_date": date_str,
                "description": description,
                "merchant": merchant,
                "amount": amount,
                "currency": "",
                "account": parsed.account,
                "bank": parsed.bank,
                "account_type": parsed.account_type,
                "account_ref": parsed.account_ref,
                "category": categorize(merchant, description, amount),
                "source_file": parsed.source_file,
                "dedupe_hash": dedupe_hash(parsed.account, date_str, description, amount),
            }
        )
    return records


def import_dataframe(parsed: ParsedStatement) -> dict:
    """Write a parsed statement to the database, skipping duplicates."""
    records = to_records(parsed)
    inserted = db.insert_transactions(records)
    return {
        "total": len(records),
        "inserted": inserted,
        "skipped": len(records) - inserted,
    }
