"""Accounts view: spending split by account type, bank and individual card."""
from __future__ import annotations

import plotly.express as px
import streamlit as st

from financer import analytics
from financer.ui import load_data, money, month_selector, sidebar

st.set_page_config(page_title="Accounts · personal-financer", page_icon="🏦", layout="wide")
sidebar()
st.title("🏦 Accounts: banks & cards")
st.caption("Spending broken down by account type (savings vs credit card), by bank, and by individual card.")

df = load_data()
if df.empty:
    st.info("No data yet — upload statements on the Home page. Each one is tagged with its bank & type.")
    st.stop()

month = month_selector(df, "Month", include_all=True)


def _category_pie(sub, title):
    cb = analytics.category_breakdown(sub, month)
    if cb.empty:
        st.caption("No expenses in this period.")
        return
    fig = px.pie(cb.head(10), names="category", values="amount", hole=0.45, title=title)
    fig.update_layout(margin=dict(t=40, b=0, l=0, r=0), height=320, showlegend=True)
    st.plotly_chart(fig, width="stretch")


# ---------------------------------------------------------------- KPIs
savings = df[df["account_type"] == "Savings"]
cards = df[df["account_type"] == "Credit Card"]
sav_spend = analytics.summary(savings, month)["total_expense"]
cc_spend = analytics.summary(cards, month)["total_expense"]

k1, k2, k3, k4 = st.columns(4)
k1.metric("Savings spend", money(sav_spend))
k2.metric("Credit-card spend", money(cc_spend))
k3.metric("Banks", f"{df['bank'].nunique()}")
k4.metric("Cards", f"{cards['account_ref'].replace('', None).dropna().nunique()}")

# ---------------------------------------------- Savings vs Credit Card
st.markdown("---")
st.subheader("💳 Savings vs Credit Card")
col1, col2 = st.columns(2)
with col1:
    st.markdown(f"**Savings accounts** — {money(sav_spend)}")
    if savings.empty:
        st.caption("No savings-account statements imported yet.")
    else:
        _category_pie(savings, "Savings — by category")
with col2:
    st.markdown(f"**Credit cards** — {money(cc_spend)}")
    if cards.empty:
        st.caption("No credit-card statements imported yet.")
    else:
        _category_pie(cards, "Credit cards — by category")

# ---------------------------------------------------- Expenses by bank
st.markdown("---")
st.subheader("🏛️ Expenses by bank")
bank_tot = analytics.dimension_totals(df, "bank", month)
if bank_tot.empty:
    st.caption("No expenses in this period.")
else:
    cba = st.columns([2, 3])
    with cba[0]:
        fig = px.bar(bank_tot, x="amount", y="bank", orientation="h", title="Total spend per bank",
                     labels={"amount": "Spent", "bank": ""})
        fig.update_traces(marker_color="#4C78A8")
        fig.update_layout(yaxis=dict(autorange="reversed"), height=360, margin=dict(t=40, b=0, l=0, r=0))
        st.plotly_chart(fig, width="stretch")
    with cba[1]:
        long = analytics.category_by_dimension(df, "bank", month)
        fig = px.bar(long, x="bank", y="amount", color="category", title="Categories by bank",
                     labels={"amount": "Spent", "bank": ""})
        fig.update_layout(barmode="stack", height=360, margin=dict(t=40, b=0, l=0, r=0),
                          legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig, width="stretch")

# -------------------------------------------- Expenses by credit card
st.markdown("---")
st.subheader("💳 Expenses by credit card")
if cards.empty:
    st.caption("No credit-card statements imported yet.")
else:
    cc = cards.copy()
    cc["card"] = cc.apply(
        lambda r: f"{r['bank']} ••{r['account_ref']}" if r["account_ref"] else r["bank"], axis=1
    )
    card_tot = analytics.dimension_totals(cc, "card", month)
    ccc = st.columns([2, 3])
    with ccc[0]:
        fig = px.bar(card_tot, x="amount", y="card", orientation="h", title="Total spend per card",
                     labels={"amount": "Spent", "card": ""})
        fig.update_traces(marker_color="#E45756")
        fig.update_layout(yaxis=dict(autorange="reversed"), height=340, margin=dict(t=40, b=0, l=0, r=0))
        st.plotly_chart(fig, width="stretch")
    with ccc[1]:
        long = analytics.category_by_dimension(cc, "card", month)
        fig = px.bar(long, x="card", y="amount", color="category", title="Categories by card",
                     labels={"amount": "Spent", "card": ""})
        fig.update_layout(barmode="stack", height=340, margin=dict(t=40, b=0, l=0, r=0),
                          legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig, width="stretch")

# --------------------------------------------------------- Account table
st.markdown("---")
st.subheader("📒 All accounts")
at = analytics.account_table(df, month)
if not at.empty:
    show = at.assign(
        expense=at["expense"].map(money), income=at["income"].map(money),
        account_ref=at["account_ref"].map(lambda r: f"••{r}" if r else "—"),
    ).rename(columns={
        "bank": "Bank", "account_type": "Type", "account_ref": "Card/Acct",
        "account": "Label", "expense": "Spent", "income": "Income", "count": "Txns",
    })
    st.dataframe(show, width="stretch", hide_index=True)
