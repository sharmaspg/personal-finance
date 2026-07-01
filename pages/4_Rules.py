"""Rules editor: tune how merchants get categorized."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from financer import db
from financer.categorize import (
    add_rule,
    all_categories,
    categorize,
    load_rules,
    reload_rules,
    save_rules,
)
from financer.ui import load_data, refresh_data, sidebar

st.set_page_config(page_title="Rules · personal-financer", page_icon="🏷️", layout="wide")
sidebar()
st.title("🏷️ Categorization rules")
st.caption(
    "Each row maps a keyword to a category. The first matching rule (top to bottom) wins. "
    "Use plain text for substring matches, or prefix with `re:` for a regular expression."
)

rules = load_rules()
rows = [{"category": cat, "pattern": pat} for cat, pats in rules.items() for pat in pats]
df_rules = pd.DataFrame(rows, columns=["category", "pattern"])

# --- add a new category / rule from a keyword ---
NEW_CATEGORY = "➕ New category…"
with st.expander("➕ Add a new category or rule", expanded=False):
    st.caption(
        "Paste part of a transaction (a merchant or description) as the keyword, "
        "pick or name a category, and future matching transactions get that "
        "category automatically."
    )
    pattern = st.text_input(
        "Keyword / pattern to match",
        placeholder="e.g. close loan account",
        key="add_pattern",
    )
    existing = all_categories()
    pick = st.selectbox("Category", [NEW_CATEGORY] + existing, key="add_cat_pick")
    new_name = ""
    if pick == NEW_CATEGORY:
        new_name = st.text_input("New category name", placeholder="e.g. Loan Closure", key="add_cat_new")
    category = new_name if pick == NEW_CATEGORY else pick

    prioritize = st.checkbox(
        "Match before broader categories (recommended for new categories)",
        value=True,
        help="A new category is placed at the top so a specific rule wins over a "
        "generic one already present, e.g. Loan Closure beats Cash & Transfers.",
    )
    if pattern.strip():
        st.write(f"Preview — this keyword currently categorizes as **{categorize('', pattern)}**")

    if st.button("➕ Add rule & re-categorize", type="primary", key="add_rule_btn"):
        if not pattern.strip():
            st.warning("Enter a keyword to match.")
        elif not category.strip():
            st.warning("Pick or name a category.")
        elif add_rule(category, pattern, prioritize=prioritize):
            changed = db.recategorize_all(categorize)
            refresh_data()
            st.success(
                f"Added '{pattern.strip()}' → **{category.strip()}**. "
                f"Re-categorized {changed} transaction(s)."
            )
            st.rerun()
        else:
            st.info("That rule already exists.")

# --- quick tester ---
with st.expander("🔎 Test a description", expanded=False):
    sample = st.text_input("Type a transaction description", "SWIGGY ORDER BANGALORE")
    if sample:
        st.write(f"→ categorized as **{categorize('', sample)}**")

st.markdown("### Edit rules")
edited = st.data_editor(
    df_rules,
    num_rows="dynamic",
    width="stretch",
    column_config={
        "category": st.column_config.TextColumn("Category", required=True),
        "pattern": st.column_config.TextColumn("Keyword / pattern", required=True),
    },
    key="rules_editor",
)

c1, c2 = st.columns([1, 3])
with c1:
    save = st.button("💾 Save rules", type="primary")
with c2:
    apply_now = st.checkbox("Re-categorize all existing transactions after saving", value=True)

if save:
    # Rebuild the ordered dict, preserving the order categories first appear in.
    new_rules: dict[str, list[str]] = {}
    for _, r in edited.iterrows():
        cat = str(r["category"]).strip()
        pat = str(r["pattern"]).strip()
        if not cat or not pat:
            continue
        new_rules.setdefault(cat, []).append(pat)
    save_rules(new_rules)
    reload_rules()
    msg = f"Saved {sum(len(v) for v in new_rules.values())} rules across {len(new_rules)} categories."
    if apply_now:
        changed = db.recategorize_all(categorize)
        refresh_data()
        msg += f" Re-categorized {changed} transaction(s)."
    st.success(msg)

# --- show what's currently uncategorized so the user knows what to add ---
st.markdown("---")
st.markdown("### ❓ Uncategorized merchants")
data = load_data()
if data.empty:
    st.caption("No transactions loaded yet.")
else:
    unc = data[(data["category"] == "Uncategorized") & (data["expense"] > 0)]
    if unc.empty:
        st.success("Everything is categorized. 🎉")
    else:
        grp = (
            unc.groupby("merchant")["expense"].agg(["sum", "size"]).reset_index()
            .sort_values("sum", ascending=False).head(25)
            .rename(columns={"merchant": "Merchant", "sum": "Spent", "size": "Count"})
        )
        st.caption(f"{unc['merchant'].nunique()} merchant(s) need rules. Top by spend:")
        st.dataframe(grp, width="stretch", hide_index=True)
