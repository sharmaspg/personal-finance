"""Transactions: browse, filter, fix categories, and manage imported data."""
from __future__ import annotations

import streamlit as st

from financer import db
from financer.categorize import all_categories
from financer.ui import load_data, money_exact, refresh_data, sidebar

st.set_page_config(page_title="Transactions · personal-financer", page_icon="📋", layout="wide")
sidebar()
st.title("📋 Transactions")

df = load_data()
if df.empty:
    st.info("No data yet — upload a statement on the Home page.")
    st.stop()

# --- filters ---
f1, f2, f3, f4 = st.columns(4)
months = ["All"] + sorted(df["month"].dropna().unique().tolist())[::-1]
month = f1.selectbox("Month", months)
cats = ["All"] + sorted(df["category"].unique().tolist())
cat = f2.selectbox("Category", cats)
banks = ["All"] + sorted(df["bank"].unique().tolist())
bank = f3.selectbox("Bank", banks)
types = ["All"] + sorted(df["account_type"].unique().tolist())
acct_type = f4.selectbox("Account type", types)

g1, g2 = st.columns([2, 3])
accts = ["All"] + sorted(df["account"].unique().tolist())
acct = g1.selectbox("Account", accts)
search = g2.text_input("Search description / merchant")

view = df.copy()
if month != "All":
    view = view[view["month"] == month]
if cat != "All":
    view = view[view["category"] == cat]
if bank != "All":
    view = view[view["bank"] == bank]
if acct_type != "All":
    view = view[view["account_type"] == acct_type]
if acct != "All":
    view = view[view["account"] == acct]
if search:
    s = search.lower()
    view = view[
        view["description"].str.lower().str.contains(s, na=False)
        | view["merchant"].str.lower().str.contains(s, na=False)
    ]

st.caption(f"{len(view):,} transaction(s) · expenses {money_exact(view['expense'].sum())} · income {money_exact(view['income'].sum())}")

# --- editable grid (fix categories inline) ---
grid = view[["id", "txn_date", "bank", "account_type", "merchant", "description",
             "amount", "category", "account"]].copy()
grid["txn_date"] = grid["txn_date"].dt.date
edited = st.data_editor(
    grid,
    width="stretch",
    hide_index=True,
    disabled=["id", "txn_date", "bank", "account_type", "merchant", "description", "amount", "account"],
    column_config={
        "id": None,
        "category": st.column_config.SelectboxColumn("Category", options=all_categories(), required=True),
        "amount": st.column_config.NumberColumn("Amount", format="%.2f"),
    },
    key="txn_editor",
)

if st.button("💾 Save category changes", type="primary"):
    changed = 0
    orig = grid.set_index("id")["category"].to_dict()
    for _, r in edited.iterrows():
        if r["category"] != orig.get(r["id"]):
            db.update_category(int(r["id"]), str(r["category"]))
            changed += 1
    refresh_data()
    st.success(f"Updated {changed} transaction(s).")

# --- export ---
st.download_button(
    "⬇️ Download filtered view (CSV)",
    data=view.drop(columns=["is_expense", "expense", "income"], errors="ignore").to_csv(index=False).encode("utf-8"),
    file_name="transactions.csv",
    mime="text/csv",
)

# --- manage data ---
st.markdown("---")
with st.expander("🗑️ Manage imported data"):
    sources = db.list_sources()
    if sources:
        to_delete = st.selectbox("Delete all transactions from a source file", ["(choose)"] + sources)
        if to_delete != "(choose)" and st.button(f"Delete '{to_delete}'"):
            n = db.delete_by_source(to_delete)
            refresh_data()
            st.success(f"Deleted {n} transaction(s) from {to_delete}.")
    st.markdown("**Danger zone**")
    confirm = st.checkbox("I understand this deletes ALL transactions")
    if st.button("Clear entire database", disabled=not confirm):
        db.clear_all()
        refresh_data()
        st.success("All transactions deleted.")
