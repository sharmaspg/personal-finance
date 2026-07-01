"""Identify a statement's bank, account type and account/card number.

Detection reads only the statement's *metadata region* (the header block above
the transaction table) for the bank and account number, so counterparty names
inside transaction descriptions don't confuse it. The user always confirms the
result on the upload page before importing.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass
from functools import lru_cache

import yaml

from .paths import CONFIG_DIR
from .parsing.csv_parser import _find_header_index_csv, _looks_like_header, _decode

ACCOUNT_TYPES = ["Savings", "Credit Card", "Other"]

_IFSC_RE = re.compile(r"IFSC\s*(?:code)?\s*[:\-]*\s*([A-Z]{4}0[A-Z0-9]{6})", re.IGNORECASE)
_ACCT_NO_RE = re.compile(r"(?:account|a/c)\s*(?:no\.?|number)?\s*[:#\-]*\s*([0-9Xx*]{6,})", re.IGNORECASE)
_CARD_PATTERNS = [
    re.compile(r"card\s*(?:no\.?|number)?\s*[:#\-]*\s*(?:[0-9Xx*]{2,}[\s\-]*){2,}(\d{4})", re.IGNORECASE),
    re.compile(r"ending\s*(?:in|with)?\s*(\d{4})", re.IGNORECASE),
    re.compile(r"[Xx*]{4,}[\s\-]*(\d{4})"),
]


@dataclass
class Detection:
    bank: str = ""
    account_type: str = ""
    account_ref: str = ""

    @property
    def label(self) -> str:
        parts = [p for p in (self.bank, self.account_type) if p]
        base = " ".join(parts) if parts else "Statement"
        return f"{base} ••{self.account_ref}" if self.account_ref else base


@lru_cache(maxsize=1)
def _config() -> dict:
    path = CONFIG_DIR / "banks.yaml"
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def reload_config() -> None:
    _config.cache_clear()


def known_banks() -> list[str]:
    """All bank names the config knows about (for the upload dropdown)."""
    cfg = _config()
    names = set((cfg.get("ifsc_prefixes") or {}).values())
    names |= set((cfg.get("name_patterns") or {}).keys())
    return sorted(names)


# --- text extraction ------------------------------------------------------

def _split_meta(lines: list[str]) -> tuple[str, str]:
    """Return (metadata_region, full_text) by finding the transaction header."""
    header_idx = len(lines)
    for i, line in enumerate(lines):
        cells = re.split(r"[\t,]|\s{2,}|\s(?=[A-Z])", line.strip())
        if _looks_like_header(cells):
            header_idx = i
            break
    meta = "\n".join(lines[:header_idx])
    return meta, "\n".join(lines)


def extract_text(buffer: bytes, filename: str) -> tuple[str, str]:
    """Return (metadata_text, full_text) used for detection."""
    name = filename.lower()
    if name.endswith(".pdf"):
        import pdfplumber

        lines: list[str] = []
        with pdfplumber.open(io.BytesIO(buffer)) as pdf:
            for page in pdf.pages[:2]:
                lines.extend((page.extract_text() or "").split("\n"))
        return _split_meta(lines)

    if name.endswith((".xlsx", ".xls")):
        import pandas as pd

        raw = pd.read_excel(io.BytesIO(buffer), header=None, dtype=str, nrows=60)
        lines = [" ".join("" if v is None else str(v) for v in row) for row in raw.values.tolist()]
        return _split_meta(lines)

    text = _decode(buffer)
    lines = text.splitlines()[:60]
    idx = _find_header_index_csv("\n".join(lines))
    return "\n".join(lines[:idx]), "\n".join(lines)


# --- detection ------------------------------------------------------------

def _detect_bank(meta: str) -> str:
    cfg = _config()
    m = _IFSC_RE.search(meta)
    if m:
        prefix = m.group(1)[:4].upper()
        bank = (cfg.get("ifsc_prefixes") or {}).get(prefix)
        if bank:
            return bank
    for bank, patterns in (cfg.get("name_patterns") or {}).items():
        for pat in patterns:
            if re.search(pat, meta, re.IGNORECASE):
                return bank
    return ""


def _detect_type(full_text: str, meta: str) -> str:
    cfg = _config().get("type_signatures") or {}
    scores = {t: 0 for t in cfg}
    low = full_text.lower()
    for t, sigs in cfg.items():
        for sig in sigs:
            if sig.lower() in low:
                scores[t] += 1
    best = max(scores, key=lambda k: scores[k]) if scores else ""
    if scores.get(best, 0) == 0:
        # No explicit signal: an IFSC + balance strongly implies a bank account.
        return "Savings" if _IFSC_RE.search(meta) else "Other"
    return best


def _detect_ref(meta: str, full_text: str, account_type: str) -> str:
    if account_type == "Credit Card":
        for rx in _CARD_PATTERNS:
            m = rx.search(meta) or rx.search(full_text)
            if m:
                return m.group(1)
        return ""
    # Bank account: last 4 digits of the account number.
    m = _ACCT_NO_RE.search(meta)
    if m:
        digits = re.sub(r"\D", "", m.group(1))
        if len(digits) >= 4:
            return digits[-4:]
    return ""


def detect_statement(buffer: bytes, filename: str) -> Detection:
    meta, full_text = extract_text(buffer, filename)
    bank = _detect_bank(meta)
    account_type = _detect_type(full_text, meta)
    account_ref = _detect_ref(meta, full_text, account_type)
    return Detection(bank=bank, account_type=account_type, account_ref=account_ref)
