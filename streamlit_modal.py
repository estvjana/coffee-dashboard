# ==========================================================
# Project 4 – Data Collection & Streamlit App
# Author: Ana J. Abreu Estevez
# Course: DTSX 3601-002
# Date: 2025-10-02
# Description:
#  Modal app to run the Streamlit dashboard for Alice Jules Coffee products.
#  Uses Supabase as the backend database.
#  Make sure to set SUPABASE_URL and SUPABASE_KEY as secrets in Modal
#  Note: This file is named modal_app.py to avoid confusion with streamlit_app.py.
#  To run locally, use `streamlit run streamlit_modal.py`.
#  Deploy with `modal app deploy modal_app.py`.
#  Access the app at the URL provided by Modal after deployment.
# ==========================================================

# streamlit_modal.py
import os
from typing import List, Optional

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv
from supabase import create_client

# --- Bootstrap ---
load_dotenv()  # load .env if present

URL = os.getenv("SUPABASE_URL")
KEY = os.getenv("SUPABASE_KEY")

st.set_page_config(page_title="Alice Jules Coffee — Products", layout="wide")

if not URL or not KEY:
    st.error(
        "Missing SUPABASE_URL or SUPABASE_KEY in your environment/secrets. "
        "Add them to .env locally or to your Modal secret."
    )
    st.stop()

sb = create_client(URL, KEY)

st.title("☕ Alice Jules Coffee — Products Dashboard")

# --- Data fetch and prep ---
@st.cache_data(ttl=60)
def fetch_products(limit: int = 500) -> pd.DataFrame:
    resp = sb.table("products").select("*").order("updated_at", desc=True).limit(limit).execute()
    rows: List[dict] = resp.data or []
    df = pd.DataFrame(rows)

    if df.empty:
        
        for c in ("title", "brand", "price", "price_min", "source_url", "extracted_at", "updated_at"):
            if c not in df.columns:
                df[c] = pd.Series(dtype="object")
        return df

        # Parse dates
    for col in ("extracted_at", "updated_at"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")

    
    def _price_min_from_string(price_str: Optional[str]):
        if not isinstance(price_str, str):
            return None
        s = price_str.replace(",", "")
        import re
        m = re.search(r"(\d+(?:\.\d+)?)", s)  # match first number: "$ 11.99 – $ 19.99", "$5.00", etc.
        try:
            return float(m.group(1)) if m else None
        except Exception:
            return None

    if "price_min" not in df.columns or not pd.api.types.is_numeric_dtype(df["price_min"]):
        if "price" in df.columns:
            df["price_min"] = df["price"].apply(_price_min_from_string)
        else:
            df["price_min"] = None

    # Ensure some key columns exist
    for req in ("title", "brand", "price", "source_url"):
        if req not in df.columns:
            df[req] = None

    return df


df = fetch_products()

# --- Top table ---
if "updated_at" in df.columns and not df["updated_at"].dropna().empty:
    last_update_val = df["updated_at"].max()
    try:
        last_update = pd.to_datetime(last_update_val).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        last_update = "—"
else:
    last_update = "—"

st.caption(f"{len(df)} rows · last update: {last_update}")

table_cols = [c for c in ["title", "brand", "price", "price_min", "source_url", "extracted_at", "updated_at"] if c in df.columns]
st.dataframe(
    df[table_cols],
    use_container_width=True,
    hide_index=True
)

# --- Two-up charts ---
col1, col2 = st.columns(2, gap="large")

# 1) Brand counts (Plotly bar)
with col1:
    st.subheader("Count by brand")
    if "brand" in df.columns and not df.empty:
        counts = df["brand"].fillna("Unknown").value_counts().reset_index()
        counts.columns = ["brand", "count"]
        fig_bar = px.bar(
            counts,
            x="brand",
            y="count",
            text="count",
            template="plotly_white",
        )
        fig_bar.update_traces(textposition="outside", marker_line_width=0.3, marker_line_color="rgba(0,0,0,0.3)")
        fig_bar.update_layout(
            margin=dict(l=10, r=10, t=10, b=10),
            height=320,
            xaxis_title="Brand",
            yaxis_title="Items",
        )
        st.plotly_chart(fig_bar, use_container_width=True)
    else:
        st.info("No brand data.")
# 2) Pinteractive histogram (Plotly)
with col2:
    st.subheader("Price (min) distribution")

    
    brands = sorted(df["brand"].fillna("Unknown").unique()) if "brand" in df.columns else []
    sel_brands = st.multiselect("Filter by brand", options=brands, default=brands)

    fdf = df.copy()
    if "brand" in fdf.columns and sel_brands:
        fdf = fdf[fdf["brand"].fillna("Unknown").isin(sel_brands)]

    #
    prices = fdf["price_min"].dropna().astype(float) if "price_min" in fdf.columns else pd.Series(dtype=float)

    if prices.empty:
        st.info("No numeric price data to chart.")
    else:
        # Controls
        min_price = float(prices.min())
        max_price = float(prices.max())
        pmin, pmax = st.slider(
            "Price range ($)", min_value=min_price, max_value=max_price, value=(min_price, max_price), step=0.5
        )
        nbins = st.slider("Number of bins", 5, 40, 15)
        normalize = st.toggle("Normalize to percentage", value=False)

        plot_df = fdf[(fdf["price_min"] >= pmin) & (fdf["price_min"] <= pmax)].copy()

        fig_hist = px.histogram(
            plot_df,
            x="price_min",
            nbins=nbins,
            histnorm="percent" if normalize else None,
            template="plotly_white",
            hover_data={"title": True, "brand": True, "price_min": ":.2f"},
        )
        fig_hist.update_traces(marker_line_width=0.5, marker_line_color="rgba(0,0,0,0.25)")
        fig_hist.update_layout(
            margin=dict(l=10, r=10, t=10, b=10),
            height=320,
            bargap=0.1,
            xaxis_title="Price (USD)",
            yaxis_title="Percent of items" if normalize else "Count of items",
            hoverlabel=dict(bgcolor="white", font_size=12),
        )
        fig_hist.update_xaxes(ticks="outside", tickprefix="$", showgrid=True)
        fig_hist.update_yaxes(showgrid=True, rangemode="tozero")

        st.plotly_chart(fig_hist, use_container_width=True)

# --- Raw table sample ---
st.divider()
st.write("**Raw (first 20 rows)**")
st.dataframe(df.head(20), use_container_width=True, hide_index=True)
