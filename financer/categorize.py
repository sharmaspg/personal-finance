"""Keyword/regex based transaction categorizer.

Rules live in config/categories.yaml as `category -> [patterns]`. The first
category (in file order) with a matching pattern wins. Plain patterns are
case-insensitive substring matches; prefix with `re:` for a regular expression.
"""
from __future__ import annotations

import re
from functools import lru_cache

import yaml

from .paths import CATEGORIES_FILE

UNCATEGORIZED = "Uncategorized"

# Categories representing internal transfers between your own accounts — e.g.
# paying a credit-card bill from a bank account, and the matching payment shown
# on the card. These are excluded from spend/income totals to avoid counting the
# same money twice. Matched case-insensitively against a transaction's category.
EXCLUDED_CATEGORIES = {"credit card payment"}


def is_excluded_category(category: str) -> bool:
    """True if a category is an internal transfer excluded from spend/income totals."""
    return str(category or "").strip().lower() in EXCLUDED_CATEGORIES


def load_rules() -> dict[str, list[str]]:
    if not CATEGORIES_FILE.exists():
        return {}
    with open(CATEGORIES_FILE, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    # Normalize to {category: [str, ...]}.
    return {str(k): [str(p) for p in (v or [])] for k, v in data.items()}


def save_rules(rules: dict[str, list[str]]) -> None:
    with open(CATEGORIES_FILE, "w", encoding="utf-8") as fh:
        yaml.safe_dump(rules, fh, sort_keys=False, allow_unicode=True)
    _compiled.cache_clear()


@lru_cache(maxsize=1)
def _compiled() -> list[tuple[str, list[re.Pattern]]]:
    """Compile rules once into [(category, [pattern, ...]), ...] preserving order."""
    compiled: list[tuple[str, list[re.Pattern]]] = []
    for category, patterns in load_rules().items():
        regexes: list[re.Pattern] = []
        for pat in patterns:
            if pat.startswith("re:"):
                try:
                    regexes.append(re.compile(pat[3:], re.IGNORECASE))
                except re.error:
                    continue
            else:
                regexes.append(re.compile(re.escape(pat), re.IGNORECASE))
        if regexes:
            compiled.append((category, regexes))
    return compiled


def reload_rules() -> None:
    """Call after editing categories.yaml so the next categorize() picks it up."""
    _compiled.cache_clear()


def add_rule(category: str, pattern: str, prioritize: bool = True) -> bool:
    """Add `pattern` to `category`, creating the category if it's new.

    Because the first matching category (top to bottom) wins, a NEW category is
    inserted at the TOP when `prioritize` is set, so a specific rule (e.g.
    "close loan account" -> Loan Closure) beats a broader one already present
    (e.g. "rtgs" -> Cash & Transfers). Returns True if anything was added.
    """
    category = (category or "").strip()
    pattern = (pattern or "").strip()
    if not category or not pattern:
        return False
    rules = load_rules()
    if category in rules:
        if pattern in rules[category]:
            return False
        rules[category].append(pattern)
    elif prioritize:
        rules = {category: [pattern], **rules}
    else:
        rules[category] = [pattern]
    save_rules(rules)
    reload_rules()
    return True


def learn_from_edit(merchant: str, category: str) -> str | None:
    """Teach a rule from a manual category edit so future transactions match.

    Derives a stable keyword from the merchant's first significant tokens and
    adds it as a top-priority rule (so a specific merchant beats broad buckets
    like Cash & Transfers). Returns the keyword, or None if none could be
    derived or the category is the Uncategorized fallback.
    """
    if not category or category == UNCATEGORIZED:
        return None
    from .normalize import merchant_key

    keyword = merchant_key(merchant)
    if not keyword or len(keyword.replace(" ", "")) < 3:
        return None
    add_rule(category, keyword, prioritize=True)
    return keyword


def categorize(merchant: str, description: str = "", amount: float | None = None) -> str:
    """Return the category for a transaction based on its text."""
    text = f"{merchant or ''} {description or ''}".strip()
    if not text:
        return UNCATEGORIZED
    for category, regexes in _compiled():
        for rx in regexes:
            if rx.search(text):
                return category
    return UNCATEGORIZED


def all_categories() -> list[str]:
    """Categories defined in the rules file, plus the Uncategorized fallback."""
    cats = list(load_rules().keys())
    if UNCATEGORIZED not in cats:
        cats.append(UNCATEGORIZED)
    return cats
