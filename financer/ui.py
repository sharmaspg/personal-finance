"""Shared Streamlit helpers: data loading, currency formatting, and the sidebar."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from . import db

CURRENCIES = {
    "₹  Indian Rupee": "₹",
    "$  US Dollar": "$",
    "€  Euro": "€",
    "£  British Pound": "£",
    "AED  Dirham": "AED ",
    "(none)": "",
}


@st.cache_data(show_spinner=False)
def get_data(_cache_key: float) -> pd.DataFrame:
    """Load all transactions. `_cache_key` busts the cache when data changes."""
    return db.load_transactions()


def load_data() -> pd.DataFrame:
    return get_data(st.session_state.get("data_version", 0))


def refresh_data() -> None:
    """Call after any write so cached reads reload."""
    st.session_state["data_version"] = st.session_state.get("data_version", 0) + 1
    get_data.clear()


def currency_symbol() -> str:
    return st.session_state.get("currency_symbol", "₹")


def money(value: float) -> str:
    sym = currency_symbol()
    try:
        return f"{sym}{value:,.0f}"
    except (TypeError, ValueError):
        return f"{sym}0"


def money_exact(value: float) -> str:
    sym = currency_symbol()
    return f"{sym}{value:,.2f}"


def sidebar() -> None:
    """Render the shared sidebar (currency picker + dataset info)."""
    with st.sidebar:
        st.markdown("### ⚙️ Settings")
        choice = st.selectbox("Currency", list(CURRENCIES.keys()), index=0, key="currency_choice")
        st.session_state["currency_symbol"] = CURRENCIES[choice]

        df = load_data()
        st.markdown("---")
        if df.empty:
            st.info("No data yet. Upload a statement on the **Home** page.")
        else:
            months = df["month"].nunique()
            st.caption(
                f"**{len(df):,}** transactions  \n"
                f"**{months}** month(s)  \n"
                f"**{df['account'].nunique()}** account(s)"
            )


def month_selector(df: pd.DataFrame, label: str = "Month", include_all: bool = True) -> str:
    from .analytics import available_months

    months = available_months(df)
    options = (["All"] if include_all else []) + months[::-1]
    if not options:
        return "All"
    return st.selectbox(label, options, index=0)
