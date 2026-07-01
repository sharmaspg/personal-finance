"""personal-financer — Home: upload statements and see an at-a-glance overview.

Run with:  streamlit run app.py
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from financer import analytics, db
from financer.categorize import categorize
from financer.detect import ACCOUNT_TYPES, detect_statement, known_banks
from financer.parsing import csv_parser, loader
from financer.ui import load_data, money, refresh_data, sidebar

st.set_page_config(page_title="personal-financer", page_icon="💰", layout="wide")
db.init_db()
sidebar()

st.title("💰 personal-financer")
st.caption("Upload your bank & credit-card statements, then explore your spending in the pages on the left.")


# --------------------------------------------------------------------------
# Upload & import
# --------------------------------------------------------------------------
def render_identity(buffer: bytes, filename: str, key: str) -> dict:
    """Auto-detect bank / account type / card number and let the user confirm."""
    det = detect_statement(buffer, filename)

    banks = known_banks()
    options = banks + ["✏️ Other…"]
    default_idx = banks.index(det.bank) if det.bank in banks else len(options) - 1
    msg = f"Detected **{det.label}**" if det.bank or det.account_ref else "Couldn't auto-detect — please set below."
    st.caption(msg)

    c1, c2, c3 = st.columns(3)
    with c1:
        choice = st.selectbox("Bank", options, index=default_idx, key=f"bank_{key}")
        bank = st.text_input("Bank name", value=det.bank, key=f"bankother_{key}") if choice == "✏️ Other…" else choice
    with c2:
        type_idx = ACCOUNT_TYPES.index(det.account_type) if det.account_type in ACCOUNT_TYPES else 0
        account_type = st.selectbox("Account type", ACCOUNT_TYPES, index=type_idx, key=f"type_{key}")
    with c3:
        account_ref = st.text_input("Account / card last 4", value=det.account_ref, key=f"ref_{key}",
                                    max_chars=4, help="Used to group spend by individual card/account.")

    suggested = " ".join(p for p in (bank, account_type) if p) or filename.rsplit(".", 1)[0]
    if account_ref:
        suggested += f" ••{account_ref}"
    account = st.text_input("Account label (shown on the dashboard)", value=suggested, key=f"acctlabel_{key}")

    return {"account": account, "bank": bank, "account_type": account_type, "account_ref": account_ref}


def render_tabular_importer(buffer: bytes, filename: str, identity: dict, key: str) -> None:
    account = identity["account"]
    try:
        raw = loader.read_tabular(buffer, filename)
    except Exception as exc:  # noqa: BLE001
        st.error(f"Could not read **{filename}**: {exc}")
        return

    st.write(f"Detected **{len(raw):,}** rows and columns: {', '.join(map(str, raw.columns))}")

    presets = loader.load_presets()
    preset_names = ["(auto-detect)"] + list(presets.keys())
    chosen_preset = st.selectbox("Column preset", preset_names, key=f"preset_{key}")

    if chosen_preset != "(auto-detect)":
        mapping = dict(presets[chosen_preset])
    else:
        mapping = csv_parser.detect_mapping(raw)

    columns = ["(none)"] + [str(c) for c in raw.columns]

    def _idx(col):
        return columns.index(str(col)) if col in raw.columns else 0

    c1, c2 = st.columns(2)
    with c1:
        date_col = st.selectbox("Date column", columns, index=_idx(mapping.get("date")), key=f"date_{key}")
        desc_col = st.selectbox("Description column", columns, index=_idx(mapping.get("description")), key=f"desc_{key}")
    AMOUNT_ONLY = "Single amount column"
    AMOUNT_FLAG = "Amount + Debit/Credit type column"
    DEBIT_CREDIT = "Separate debit / credit columns"
    if mapping.get("dc_indicator"):
        default_mode = 1
    elif mapping.get("debit") and mapping.get("credit"):
        default_mode = 2
    else:
        default_mode = 0
    with c2:
        amount_mode = st.radio(
            "Amount format",
            [AMOUNT_ONLY, AMOUNT_FLAG, DEBIT_CREDIT],
            index=default_mode,
            key=f"mode_{key}",
        )

    final_mapping: dict = {
        "date": None if date_col == "(none)" else date_col,
        "description": None if desc_col == "(none)" else desc_col,
        "date_format": mapping.get("date_format"),
    }

    if amount_mode == AMOUNT_FLAG:
        with c2:
            amount_col = st.selectbox("Amount column", columns, index=_idx(mapping.get("amount")), key=f"amt_{key}")
            dc_col = st.selectbox(
                "Debit/Credit type column", columns, index=_idx(mapping.get("dc_indicator")), key=f"dc_{key}",
                help="A column whose values are 'Debit'/'Credit' (or Dr/Cr). Rows marked Debit are treated as money out.",
            )
        final_mapping["amount"] = None if amount_col == "(none)" else amount_col
        final_mapping["dc_indicator"] = None if dc_col == "(none)" else dc_col
    elif amount_mode == AMOUNT_ONLY:
        # Credit-card exports usually list charges as positive => money out.
        default_sign_out = identity.get("account_type") == "Credit Card" or mapping.get("sign") == "debit_positive"
        with c2:
            amount_col = st.selectbox("Amount column", columns, index=_idx(mapping.get("amount")), key=f"amt_{key}")
            sign = st.radio(
                "In this column, positive numbers are…",
                ["Money in (income)", "Money out (expenses)"],
                index=1 if default_sign_out else 0,
                key=f"sign_{key}",
                help="Bank statements usually mark deposits positive; credit-card exports usually mark charges positive.",
            )
        final_mapping["amount"] = None if amount_col == "(none)" else amount_col
        final_mapping["sign"] = "credit_positive" if sign.startswith("Money in") else "debit_positive"
    else:
        with c2:
            debit_col = st.selectbox("Debit (money out) column", columns, index=_idx(mapping.get("debit")), key=f"deb_{key}")
            credit_col = st.selectbox("Credit (money in) column", columns, index=_idx(mapping.get("credit")), key=f"cre_{key}")
        final_mapping["debit"] = None if debit_col == "(none)" else debit_col
        final_mapping["credit"] = None if credit_col == "(none)" else credit_col

    parsed = loader.parse_file(
        buffer, filename, account=account or "Unspecified", mapping=final_mapping,
        bank=identity.get("bank", ""), account_type=identity.get("account_type", ""),
        account_ref=identity.get("account_ref", ""),
    )
    for w in parsed.warnings:
        st.warning(w)

    _render_preview_and_import(parsed, key)


def render_pdf_importer(buffer: bytes, filename: str, identity: dict, key: str) -> None:
    account = identity["account"]
    default_out = identity.get("account_type") == "Credit Card"
    sign = st.radio(
        "By default, treat detected amounts as…",
        ["Expenses (money out)", "Income (money in)"],
        index=0 if default_out else 0,
        horizontal=True,
        key=f"pdfsign_{key}",
        help="Amounts explicitly marked Cr/Dr are always handled automatically; this only affects unmarked ones.",
    )
    pdf_sign = "expense" if sign.startswith("Expenses") else "income"
    with st.spinner("Extracting transactions from PDF…"):
        parsed = loader.parse_file(
            buffer, filename, account=account or "Unspecified", pdf_sign=pdf_sign,
            bank=identity.get("bank", ""), account_type=identity.get("account_type", ""),
            account_ref=identity.get("account_ref", ""),
        )
    for w in parsed.warnings:
        st.warning(w)
    st.info("PDF extraction is best-effort — review the preview carefully before importing.")
    _render_preview_and_import(parsed, key)


def _render_preview_and_import(parsed: loader.ParsedStatement, key: str) -> None:
    std = parsed.standard
    if std.empty:
        st.warning("No transactions to import from this file yet.")
        return

    preview = std.copy()
    preview["category"] = [categorize("", d) for d in preview["description"]]
    preview = preview.assign(
        txn_date=pd.to_datetime(preview["txn_date"]).dt.date,
        type=preview["amount"].map(lambda a: "expense" if a < 0 else "income"),
    )
    st.dataframe(
        preview[["txn_date", "description", "amount", "type", "category"]].head(50),
        width="stretch",
        hide_index=True,
    )
    exp = float(std.loc[std["amount"] < 0, "amount"].abs().sum())
    inc = float(std.loc[std["amount"] > 0, "amount"].sum())
    st.caption(f"Ready to import **{len(std):,}** transactions — expenses {money(exp)}, income {money(inc)}.")

    if st.button("⬇️ Import to database", key=f"import_{key}", type="primary"):
        result = loader.import_dataframe(parsed)
        refresh_data()
        st.success(
            f"Imported **{result['inserted']:,}** new transactions "
            f"({result['skipped']:,} duplicates skipped)."
        )


st.header("📥 Upload statements")
uploaded = st.file_uploader(
    "Drop CSV, Excel or PDF statements here",
    type=["csv", "xlsx", "xls", "pdf"],
    accept_multiple_files=True,
)

if uploaded:
    for i, up in enumerate(uploaded):
        with st.expander(f"📄 {up.name}", expanded=len(uploaded) == 1):
            buffer = up.getvalue()
            identity = render_identity(buffer, up.name, key=str(i))
            st.markdown("---")
            if up.name.lower().endswith(".pdf"):
                render_pdf_importer(buffer, up.name, identity, key=str(i))
            else:
                render_tabular_importer(buffer, up.name, identity, key=str(i))


# --------------------------------------------------------------------------
# Overview
# --------------------------------------------------------------------------
df = load_data()
st.header("📊 Overview")

if df.empty:
    st.info("Upload a statement above to get started. Try `sample_data/` if you just want to explore.")
else:
    s = analytics.summary(df)
    latest_month = analytics.available_months(df)[-1]
    s_latest = analytics.summary(df, latest_month)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total spent (all time)", money(s["total_expense"]))
    k2.metric(f"Spent in {latest_month}", money(s_latest["total_expense"]))
    k3.metric("Total income", money(s["total_income"]))
    k4.metric("Transactions", f"{s['num_transactions']:,}")

    c1, c2 = st.columns([3, 2])
    with c1:
        mt = analytics.monthly_totals(df)
        fig = px.bar(
            mt, x="month", y="expense", title="Monthly spending",
            labels={"expense": "Spent", "month": "Month"},
        )
        fig.update_traces(marker_color="#4C78A8")
        fig.update_layout(margin=dict(t=40, b=0, l=0, r=0), height=340)
        st.plotly_chart(fig, width="stretch")
    with c2:
        cb = analytics.category_breakdown(df, latest_month).head(8)
        fig = px.pie(cb, names="category", values="amount", hole=0.45, title=f"Categories — {latest_month}")
        fig.update_layout(margin=dict(t=40, b=0, l=0, r=0), height=340)
        st.plotly_chart(fig, width="stretch")

    st.markdown("#### Biggest expenses this month")
    top = analytics.top_expenses(df, latest_month, n=8)
    st.dataframe(
        top.assign(amount=top["amount"].map(money), txn_date=top["txn_date"].dt.date),
        width="stretch", hide_index=True,
    )
    st.caption("➡️ Explore **Monthly**, **Trends**, and **Recurring** in the sidebar for the full picture.")
