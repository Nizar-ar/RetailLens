"""RetailLens main entry point: Data Ingestion, Validation, and Platform Hub."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.config import APP_NAME, APP_SUBTITLE, DATA_DIR, UCI_DATASET_URL, get_logger
from src.data_cleaning import CleaningConfig, clean_retail_data
from src.data_loader import DataLoadError, load_dataset_file, profile_dataframe, validate_dataset
from src.database import DatabaseError, init_db, save_dataset
from src.ui_components import (
    configure_page,
    ensure_active_dataset_loaded,
    get_currency_symbol,
    render_info_panel,
    render_kpi_cards,
    render_page_header,
    render_sidebar_brand_and_status,
)

logger = get_logger("retaillens.app")

configure_page("Home & Data Import")
init_db()
ensure_active_dataset_loaded()
render_sidebar_brand_and_status()

render_page_header(
    title=APP_NAME,
    subtitle=f"{APP_SUBTITLE} — Data Ingestion, Validation & Workspace Hub",
    badge_text="SQLite Persisted",
)

# Check if an active dataset is already loaded in SQLite/session
active_meta = st.session_state.get("active_dataset_meta")
active_df = st.session_state.get("active_df")

if active_meta and isinstance(active_df, pd.DataFrame) and not active_df.empty:
    curr = get_currency_symbol()
    rev = float(active_df["Revenue"].sum()) if "Revenue" in active_df.columns else 0.0
    orders = int(active_df["InvoiceNo"].nunique()) if "InvoiceNo" in active_df.columns else len(active_df)
    render_kpi_cards(
        [
            {"label": "Active Dataset", "value": str(active_meta["name"])[:22], "sub": f"Format: {active_meta['file_format']}"},
            {"label": "Active Records", "value": f"{len(active_df):,}", "sub": f"Status: {active_meta['cleaning_status']}"},
            {"label": "Distinct Orders", "value": f"{orders:,}", "sub": f"Period: {active_meta.get('date_min') or 'N/A'} to {active_meta.get('date_max') or 'N/A'}"},
            {"label": "Gross Revenue", "value": f"{curr}{rev:,.2f}", "sub": "Use sidebar pages to explore analytics"},
        ]
    )
    st.markdown("<div style='height:0.75rem;'></div>", unsafe_allow_html=True)

tab_upload, tab_local, tab_guide = st.tabs(["Upload CSV / Excel Dataset", "Import from Local data/ Folder", "UCI Dataset Guide"])

raw_loaded_df: pd.DataFrame | None = None
loaded_meta: dict | None = None

with tab_upload:
    st.subheader("Upload Retail Transaction File")
    st.caption("Supported formats: .csv (UTF-8 / Latin-1 / CP1252) and .xlsx (OpenPyXL). Required columns: Quantity, UnitPrice.")
    uploaded_file = st.file_uploader(
        "Select a CSV or Excel dataset",
        type=["csv", "xlsx"],
        help="Upload the UCI Online Retail file (Online Retail.xlsx / CSV) or any compatible retail transaction file.",
    )
    if uploaded_file is not None:
        try:
            with st.spinner("Reading and validating uploaded file..."):
                raw_loaded_df, loaded_meta = load_dataset_file(uploaded_file)
        except DataLoadError as exc:
            st.error(f"Upload failed: {exc}")

with tab_local:
    st.subheader("Import Dataset from Local data/ Directory")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    local_files = sorted(
        [p for p in DATA_DIR.iterdir() if p.is_file() and p.suffix.lower() in {".csv", ".xlsx"}],
        key=lambda p: p.name.lower(),
    )
    if local_files:
        selected_local = st.selectbox(
            "Detected local files in data/",
            options=local_files,
            format_func=lambda p: f"{p.name} ({p.stat().st_size / (1024 * 1024):.2f} MB)",
        )
        if st.button("Load Selected Local File", type="primary"):
            try:
                with st.spinner(f"Loading {selected_local.name}..."):
                    raw_loaded_df, loaded_meta = load_dataset_file(selected_local)
                    st.session_state["staged_local_df"] = raw_loaded_df
                    st.session_state["staged_local_meta"] = loaded_meta
            except DataLoadError as exc:
                st.error(f"Failed to load local file: {exc}")

        if raw_loaded_df is None and "staged_local_df" in st.session_state:
            raw_loaded_df = st.session_state["staged_local_df"]
            loaded_meta = st.session_state["staged_local_meta"]
    else:
        st.info(
            "No .csv or .xlsx files found in RetailLens/data/. "
            "You can upload a file in the first tab or place Online Retail.xlsx inside the data/ directory."
        )

with tab_guide:
    col_g1, col_g2 = st.columns(2)
    with col_g1:
        render_info_panel(
            "Real-World Dataset: UCI Online Retail",
            f"Download the official UCI Online Retail dataset from {UCI_DATASET_URL}. "
            "It contains 541,909 real transactions occurring between December 2010 and December 2011 "
            "for a UK-based non-store online retail business.",
        )
    with col_g2:
        render_info_panel(
            "Expected & Compatible Schema",
            "Canonical columns: InvoiceNo, StockCode, Description, Quantity, InvoiceDate, UnitPrice, CustomerID, Country. "
            "RetailLens automatically normalizes common aliases (e.g., OrderID, SKU, Unit Price, Customer_ID, Date). "
            "At minimum, Quantity and UnitPrice must be present.",
        )

# Validation, profiling, and persistence flow for newly staged upload/local file
if raw_loaded_df is not None and loaded_meta is not None:
    st.divider()
    st.subheader("Validation & Data Quality Diagnostics")

    std_df, validation = validate_dataset(raw_loaded_df)
    profile = profile_dataframe(std_df)

    if validation.column_mapping:
        st.info(
            "Standardized column aliases: "
            + ", ".join(f"{src} -> {dst}" for src, dst in validation.column_mapping.items())
        )

    for warn in validation.warnings:
        st.warning(warn)

    if not validation.is_valid:
        for err in validation.errors:
            st.error(err)
        st.stop()

    render_kpi_cards(
        [
            {"label": "Raw Rows", "value": f"{profile.row_count:,}", "sub": f"{profile.column_count} columns | {profile.memory_mb:.2f} MB"},
            {"label": "Duplicate Rows", "value": f"{profile.duplicate_rows:,}", "sub": "Exact duplicate transactions"},
            {"label": "Qty / Price Issues", "value": f"{profile.negative_quantity_rows + profile.zero_quantity_rows + profile.invalid_price_rows:,}", "sub": f"Neg Qty: {profile.negative_quantity_rows:,} | Price<=0: {profile.invalid_price_rows:,}"},
            {"label": "Cancelled Invoices", "value": f"{profile.cancelled_invoice_rows:,}", "sub": f"Encoding: {loaded_meta.get('encoding')}"},
        ]
    )

    st.markdown("<div style='height:0.75rem;'></div>", unsafe_allow_html=True)
    col_prev, col_health = st.columns([3, 2])
    with col_prev:
        st.markdown("**Upload Preview (First 100 Rows)**")
        st.dataframe(std_df.head(100), use_container_width=True, height=320)
    with col_health:
        st.markdown("**Column Types & Missing Values**")
        health_df = pd.DataFrame(
            {
                "Column": profile.columns,
                "Dtype": [profile.dtypes[c] for c in profile.columns],
                "Missing": [profile.missing_counts[c] for c in profile.columns],
                "Missing %": [profile.missing_percentages[c] for c in profile.columns],
            }
        )
        st.dataframe(health_df, use_container_width=True, height=320)

    st.divider()
    st.subheader("Persist Dataset to Workspace")
    default_name = Path(loaded_meta["file_name"]).stem
    dataset_name = st.text_input("Dataset Name", value=default_name)

    act_col1, act_col2 = st.columns(2)
    with act_col1:
        if st.button("Clean with Standard Rules & Save to Database", type="primary", use_container_width=True):
            try:
                with st.spinner("Cleaning transactions and persisting to SQLite..."):
                    cleaned_df, report = clean_retail_data(std_df, CleaningConfig())
                    dataset_id = save_dataset(
                        name=dataset_name,
                        file_name=loaded_meta["file_name"],
                        file_format=loaded_meta["file_format"],
                        df=cleaned_df,
                        raw_rows=len(std_df),
                        cleaning_status="Cleaned",
                        cleaning_report=report.to_dict(),
                        set_active=True,
                    )
                    st.session_state["raw_df"] = std_df
                    st.session_state["active_df"] = cleaned_df
                    st.session_state["cleaning_report"] = report.to_dict()
                    st.session_state.pop("staged_local_df", None)
                    st.session_state.pop("staged_local_meta", None)
                    meta_list = [d for d in __import__("src.database", fromlist=["list_datasets"]).list_datasets() if d["id"] == dataset_id]
                    if meta_list:
                        st.session_state["active_dataset_meta"] = meta_list[0]
                st.success(
                    f"Saved '{dataset_name}' (ID #{dataset_id}): {report.cleaned_rows:,} clean records persisted "
                    f"({report.rows_removed:,} invalid/duplicate records removed)."
                )
                st.rerun()
            except DatabaseError as exc:
                st.error(f"Database persistence error: {exc}")

    with act_col2:
        if st.button("Save Raw Dataset & Configure Cleaning Manually", use_container_width=True):
            try:
                with st.spinner("Saving raw transactions to SQLite..."):
                    raw_with_rev = std_df.copy()
                    raw_with_rev["Quantity"] = pd.to_numeric(raw_with_rev["Quantity"], errors="coerce")
                    raw_with_rev["UnitPrice"] = pd.to_numeric(raw_with_rev["UnitPrice"], errors="coerce")
                    raw_with_rev["Revenue"] = (raw_with_rev["Quantity"] * raw_with_rev["UnitPrice"]).round(4)
                    dataset_id = save_dataset(
                        name=dataset_name,
                        file_name=loaded_meta["file_name"],
                        file_format=loaded_meta["file_format"],
                        df=raw_with_rev,
                        raw_rows=len(std_df),
                        cleaning_status="Raw (Pending Cleaning)",
                        cleaning_report=None,
                        set_active=True,
                    )
                    st.session_state["raw_df"] = std_df
                    st.session_state["active_df"] = raw_with_rev
                    st.session_state["cleaning_report"] = None
                    st.session_state.pop("staged_local_df", None)
                    st.session_state.pop("staged_local_meta", None)
                    from src.database import list_datasets
                    meta_list = [d for d in list_datasets() if d["id"] == dataset_id]
                    if meta_list:
                        st.session_state["active_dataset_meta"] = meta_list[0]
                st.success(
                    f"Saved raw dataset '{dataset_name}' (ID #{dataset_id}). "
                    "Navigate to 'Data Cleaning' in the sidebar to preview rules and apply cleaning."
                )
                st.rerun()
            except DatabaseError as exc:
                st.error(f"Database persistence error: {exc}")
elif not active_meta:
    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
    col_f1, col_f2, col_f3 = st.columns(3)
    with col_f1:
        render_info_panel(
            "1. Automated Cleaning Engine",
            "Detects duplicate transactions, credit-note cancellations, negative quantities, invalid prices, and date formats with full before/after previews.",
        )
    with col_f2:
        render_info_panel(
            "2. Executive BI & RFM Analytics",
            "Tracks KPIs, Month-over-Month growth, Pareto concentration, Repeat Buyer rates, and quantile-based RFM customer segmentation.",
        )
    with col_f3:
        render_info_panel(
            "3. SQLite Persistence & Exports",
            "Stores datasets locally in SQLite for instant SQL querying plus one-click CSV, formatted OpenPyXL Excel, Markdown, and PDF reports.",
        )
