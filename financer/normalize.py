"""Helpers for cleaning merchant names and building dedupe hashes."""
from __future__ import annotations

import hashlib
import re

# Noise tokens commonly found in bank narrations that aren't part of a merchant.
_NOISE = re.compile(
    r"\b("
    r"pos|upi|imps|neft|rtgs|ach|ecs|vps|tfr|txn|ref|rrn|auth|"
    r"purchase|payment|debit|credit|card|account|acct|transaction|"
    r"in|us|usd|inr|na"
    r")\b",
    re.IGNORECASE,
)
_NON_ALNUM = re.compile(r"[^a-z0-9& ]+", re.IGNORECASE)
_LONG_NUM = re.compile(r"\b\d{3,}\b")          # reference / card numbers
_MULTISPACE = re.compile(r"\s+")


def clean_merchant(description: str) -> str:
    """Turn a raw statement narration into a compact, comparable merchant name.

    "POS 1234XXXX5678 SWIGGY*ORDER BANGALORE IN" -> "Swiggy Order Bangalore"
    """
    if not description:
        return ""
    text = description.strip()
    text = text.replace("*", " ").replace("/", " ").replace("-", " ")
    text = _LONG_NUM.sub(" ", text)
    text = _NON_ALNUM.sub(" ", text)
    text = _NOISE.sub(" ", text)
    text = _MULTISPACE.sub(" ", text).strip()
    # Keep it readable: title-case, capped length.
    cleaned = text.title()
    return cleaned[:60] if cleaned else description.strip()[:60]


def merchant_key(merchant: str) -> str:
    """A loose key used to group recurring charges from the same merchant."""
    text = (merchant or "").lower()
    text = _LONG_NUM.sub("", text)
    text = _NON_ALNUM.sub(" ", text)
    text = _MULTISPACE.sub(" ", text).strip()
    # First 3 tokens are usually enough to identify a merchant.
    return " ".join(text.split()[:3])


def dedupe_hash(account: str, txn_date: str, description: str, amount: float) -> str:
    raw = f"{account}|{txn_date}|{description.strip().lower()}|{round(float(amount), 2)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()
