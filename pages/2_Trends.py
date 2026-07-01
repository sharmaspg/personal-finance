"""Trends view: how spending evolves across months."""
from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from financer import analytics
from financer.ui import load_data, money, sidebar

st.set_page_config(page_title="Trends · personal-financer", page_icon="📈", layout="wide")
sidebar()
st.title("📈 Spending trends")

df = load_data()
if df.empty:
    st.info("No data yet — upload a statement on the Home page.")
    st.stop()

mt = analytics.monthly_totals(df)
if len(mt) < 2:
    st.warning("You need at least two months of data to see trends. Upload more statements to unlock this view.")

# --- total expense vs income over time ---
st.subheader("Expenses vs income")
fig = go.Figure()
fig.add_bar(x=mt["month"], y=mt["expense"], name="Expenses", marker_color="#E45756")
fig.add_bar(x=mt["month"], y=mt["income"], name="Income", marker_color="#54A24B")
fig.add_trace(go.Scatter(x=mt["month"], y=mt["net"], name="Net", mode="lines+markers", line=dict(color="#4C78A8", width=3)))
fig.update_layout(barmode="group", height=380, margin=dict(t=10, b=0, l=0, r=0), legend=dict(orientation="h"))
st.plotly_chart(fig, width="stretch")

# --- month over month change ---
mom = analytics.month_over_month(df)
avg = mt["expense"].mean()
c1, c2, c3 = st.columns(3)
c1.metric("Avg monthly spend", money(avg))
if len(mom) >= 2:
    last = mom.iloc[-1]
    c2.metric(f"Latest ({last['month']})", money(last["expense"]),
              delta=None if last["change"] != last["change"] else f"{last['change_pct']:+.1f}% vs prev")
    peak = mt.loc[mt["expense"].idxmax()]
    c3.metric("Highest month", f"{peak['month']}", money(peak["expense"]))

st.markdown("---")

# --- category trend (stacked area) ---
st.subheader("Category trend over time")
trend = analytics.category_trend(df)
if trend.empty:
    st.caption("No expense data to chart.")
else:
    top_cats = trend.sum().sort_values(ascending=False).head(8).index.tolist()
    plot_df = trend[top_cats].reset_index().melt(id_vars="month", var_name="Category", value_name="Spent")
    mode = st.radio("View", ["Stacked area", "Lines", "100% stacked"], horizontal=True)
    if mode == "Lines":
        fig = px.line(plot_df, x="month", y="Spent", color="Category", markers=True)
    elif mode == "100% stacked":
        fig = px.area(plot_df, x="month", y="Spent", color="Category", groupnorm="percent")
    else:
        fig = px.area(plot_df, x="month", y="Spent", color="Category")
    fig.update_layout(height=420, margin=dict(t=10, b=0, l=0, r=0), legend=dict(orientation="h"))
    st.plotly_chart(fig, width="stretch")

    st.markdown("#### Monthly spend by category")
    table = trend[top_cats].copy()
    table.loc["▶ Total"] = table.sum()
    st.dataframe(table.map(money), width="stretch")
