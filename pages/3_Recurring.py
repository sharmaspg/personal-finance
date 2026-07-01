"""Recurring view: subscriptions, EMIs and regular bills."""
from __future__ import annotations

import streamlit as st

from financer import recurring
from financer.ui import load_data, money, money_exact, sidebar

st.set_page_config(page_title="Recurring · personal-financer", page_icon="🔁", layout="wide")
sidebar()
st.title("🔁 Recurring expenses & subscriptions")
st.caption("Charges that repeat across several months with a stable amount — your likely subscriptions and bills.")

df = load_data()
if df.empty:
    st.info("No data yet — upload a statement on the Home page.")
    st.stop()

with st.expander("Detection settings"):
    c1, c2 = st.columns(2)
    min_occ = c1.slider("Minimum months seen", 2, 6, 3,
                        help="How many separate months a merchant must appear in to count as recurring.")
    tol = c2.slider("Amount tolerance", 0.05, 0.75, 0.25, 0.05,
                    help="How much the charge amount may vary. 0.25 = within ~25%.")

rec = recurring.detect_recurring(df, min_occurrences=min_occ, amount_tolerance=tol)

if rec.empty:
    st.warning("No recurring charges detected yet. Upload a few months of statements, or relax the settings above.")
    st.stop()

monthly_total = float(rec["monthly_estimate"].sum())
yearly_total = monthly_total * 12
c1, c2, c3 = st.columns(3)
c1.metric("Recurring charges found", f"{len(rec)}")
c2.metric("Est. monthly cost", money(monthly_total))
c3.metric("Est. yearly cost", money(yearly_total))

st.markdown("---")
display = rec.assign(
    typical_amount=rec["typical_amount"].map(money_exact),
    monthly_estimate=rec["monthly_estimate"].map(money_exact),
    total_spent=rec["total_spent"].map(money_exact),
).rename(
    columns={
        "merchant": "Merchant", "category": "Category", "typical_amount": "Typical charge",
        "occurrences": "#", "months": "Months", "cadence": "Cadence",
        "first_seen": "First", "last_seen": "Last",
        "monthly_estimate": "Monthly est.", "total_spent": "Total spent",
    }
)
st.dataframe(
    display[["Merchant", "Category", "Typical charge", "Cadence", "Months", "#",
             "Monthly est.", "Total spent", "First", "Last"]],
    width="stretch", hide_index=True,
)
st.caption(
    "Tip: 'Monthly est.' normalizes each charge to a per-month cost (a yearly "
    "subscription is shown as ~1/12 of its charge)."
)
