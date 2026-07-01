"""Monthly view: drill into a single month's spending."""
from __future__ import annotations

import plotly.express as px
import streamlit as st

from financer import analytics, db
from financer.categorize import all_categories, learn_from_edit
from financer.ui import load_data, money, month_selector, refresh_data, sidebar

st.set_page_config(page_title="Monthly · personal-financer", page_icon="📅", layout="wide")
sidebar()


def _clicked_category(event) -> str | None:
    """Pull the category name out of a Plotly click/selection event (bar/pie/treemap)."""
    try:
        points = event["selection"]["points"]
    except (KeyError, TypeError):
        return None
    if not points:
        return None
    p = points[0]
    for key in ("label", "y", "x"):          # pie/treemap use label; horizontal bar uses y
        val = p.get(key)
        if isinstance(val, str) and val.strip():
            return val
    return None
st.title("📅 Monthly breakdown")

df = load_data()
if df.empty:
    st.info("No data yet — upload a statement on the Home page.")
    st.stop()

month = month_selector(df, "Select month", include_all=True)
s = analytics.summary(df, month)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Spent", money(s["total_expense"]))
k2.metric("Income", money(s["total_income"]))
k3.metric("Net", money(s["net"]))
k4.metric("Transactions", f"{s['num_transactions']:,}")

st.markdown("---")
c1, c2 = st.columns(2)

with c1:
    st.subheader("By category")
    cb = analytics.category_breakdown(df, month)
    if cb.empty:
        st.caption("No expenses in this period.")
    else:
        chart_type = st.radio(
            "Chart type", ["Bar", "Pie", "Treemap"],
            horizontal=True, key="cat_chart_type", label_visibility="collapsed",
        )
        if chart_type == "Pie":
            fig = px.pie(cb, names="category", values="amount", color="category", hole=0.45)
            fig.update_traces(textposition="inside", textinfo="percent+label")
        elif chart_type == "Treemap":
            fig = px.treemap(cb, path=["category"], values="amount", color="category")
        else:
            fig = px.bar(
                cb, x="amount", y="category", orientation="h", color="category",
                labels={"amount": "Spent", "category": ""},
            )
            fig.update_layout(yaxis=dict(autorange="reversed"), showlegend=False)
        fig.update_layout(height=400, margin=dict(t=10, b=0, l=0, r=0))
        event = st.plotly_chart(fig, width="stretch", on_select="rerun", key="cat_chart")
        st.caption("💡 Click a slice/bar to see that category's transactions below.")
        st.dataframe(
            cb.assign(amount=cb["amount"].map(money), share=(cb["share"] * 100).map("{:.1f}%".format)),
            width="stretch", hide_index=True,
        )

        selected = _clicked_category(event)
        if selected:
            detail = analytics.category_transactions(df, selected, month)
            with st.container(border=True):
                st.markdown(f"#### 🧾 {selected} — {money(detail['amount'].sum())} · {len(detail)} txn(s)")
                st.dataframe(
                    detail.assign(
                        amount=detail["amount"].map(money),
                        txn_date=detail["txn_date"].dt.date,
                    ).rename(columns={
                        "txn_date": "Date", "merchant": "Merchant", "amount": "Amount",
                        "account": "Account", "description": "Description",
                    }),
                    width="stretch", hide_index=True,
                )

with c2:
    st.subheader("Top merchants")
    tm = analytics.top_merchants(df, month, n=12)
    if tm.empty:
        st.caption("No expenses in this period.")
    else:
        st.dataframe(
            tm.assign(amount=tm["amount"].map(money)).rename(
                columns={
                    "merchant": "Merchant", "category": "Category",
                    "amount": "Spent", "count": "#",
                }
            ),
            width="stretch", hide_index=True,
        )

st.markdown("---")
st.subheader("Biggest single expenses")
top = analytics.top_expenses(df, month, n=20)
if top.empty:
    st.caption("No expenses in this period.")
else:
    grid = top.assign(txn_date=top["txn_date"].dt.date).rename(
        columns={
            "txn_date": "Date", "merchant": "Merchant", "category": "Category",
            "amount": "Amount", "account": "Account", "description": "Description",
        }
    )
    edited = st.data_editor(
        grid,
        width="stretch",
        hide_index=True,
        disabled=["id", "Date", "Merchant", "Amount", "Account", "Description"],
        column_config={
            "id": None,
            "Category": st.column_config.SelectboxColumn(
                "Category", options=all_categories(), required=True
            ),
            "Amount": st.column_config.NumberColumn("Amount", format="%.2f"),
        },
        key="monthly_top_editor",
    )
    st.caption("Changing a category saves automatically and teaches a rule so similar future transactions match.")

    # Auto-save: persist any category change immediately and learn a rule from it.
    orig = grid.set_index("id")["Category"].to_dict()
    pending = [
        (int(r["id"]), str(r["Merchant"]), str(r["Category"]))
        for _, r in edited.iterrows()
        if str(r["Category"]) != orig.get(r["id"])
    ]
    if pending:
        learned = []
        for tid, merchant, category in pending:
            db.update_category(tid, category)
            keyword = learn_from_edit(merchant, category)
            if keyword:
                learned.append(f"“{keyword}” → {category}")
        msg = f"Saved {len(pending)} category change(s)."
        if learned:
            msg += " Learned rule(s): " + "; ".join(learned) + "."
        st.session_state["_monthly_cat_msg"] = msg
        refresh_data()
        st.rerun()

    if _saved := st.session_state.pop("_monthly_cat_msg", None):
        st.success(_saved)
