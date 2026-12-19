"""Interactive Data Cleaning & Audit Engine page for RetailLens."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.data_cleaning import CleaningConfig, clean_retail_data, preview_cleaning
from src.database import DatabaseError, list_datasets, update_dataset_cleaning
from src.report_generator import export_cleaned_csv_bytes, export_cleaned_excel_bytes
from src.ui_components import (
    configure_page,
    get_active_dataframe,
    get_currency_symbol,
    render_kpi_cards,
    render_page_header,
    render_sidebar_brand_and_status,
    render_uci_onboarding_prompt,
)

configure_page("Data Cleaning Engine")
render_sidebar_brand_and_status()

render_page_header(
    title="Data Cleaning Engine",
    subtitle="Configure validation rules, preview cleaning impact, inspect flagged records, and persist clean data",
    badge_text="Audit & Preview",
)

raw_df = st.session_state.get("raw_df")
active_df = get_active_dataframe()

if (raw_df is None or not isinstance(raw_df, pd.DataFrame) or raw_df.empty) and active_df.empty:
    render_uci_onboarding_prompt()
    st.stop()

source_df = raw_df if (isinstance(raw_df, pd.DataFrame) and not raw_df.empty) else active_df
source_label = "Original Uploaded Raw Dataset" if (isinstance(raw_df, pd.DataFrame) and not raw_df.empty) else "Active Persisted Dataset"

st.caption(f"Inspecting: **{source_label}** ({len(source_df):,} records)")

curr = get_currency_symbol()

with st.expander("Cleaning Rule Configuration", expanded=True):
    col_r1, col_r2, col_r3 = st.columns(3)
    with col_r1:
        remove_duplicates = st.checkbox("Remove exact duplicate rows", value=True)
        remove_cancelled = st.checkbox("Remove cancelled invoices ('C*')", value=True)
        trim_text = st.checkbox("Trim whitespace & normalize blank strings", value=True)
    with col_r2:
        remove_bad_qty = st.checkbox("Remove Quantity <= 0", value=True)
        remove_bad_price = st.checkbox("Remove UnitPrice <= 0", value=True)
        drop_invalid_dates = st.checkbox("Drop rows with unparseable InvoiceDate", value=True)
    with col_r3:
        drop_missing_desc = st.checkbox("Drop rows missing Description", value=False)
        cust_strategy = st.radio(
            "Missing CustomerID Handling",
            options=["Label as 'Guest / Unregistered'", "Drop rows missing CustomerID"],
            index=0,
        )

config = CleaningConfig(
    standardize_columns=True,
    remove_duplicates=remove_duplicates,
    remove_cancelled_invoices=remove_cancelled,
    remove_non_positive_quantity=remove_bad_qty,
    remove_non_positive_price=remove_bad_price,
    drop_missing_description=drop_missing_desc,
    drop_missing_customer_id=(cust_strategy == "Drop rows missing CustomerID"),
    fill_missing_customer_id=(cust_strategy == "Label as 'Guest / Unregistered'"),
    drop_invalid_dates=drop_invalid_dates,
    trim_text_columns=trim_text,
)

with st.spinner("Computing cleaning preview and audit report..."):
    preview_df, report, flagged_df = preview_cleaning(source_df, config=config, flagged_limit=150)

render_kpi_cards(
    [
        {"label": "Input Rows", "value": f"{report.raw_rows:,}", "sub": "Records before cleaning"},
        {"label": "Projected Clean Rows", "value": f"{report.cleaned_rows:,}", "sub": f"Retention: {report.retention_rate_pct:.2f}%"},
        {"label": "Records Flagged / Removed", "value": f"{report.rows_removed:,}", "sub": "Excluded by active rules"},
        {"label": "Projected Gross Revenue", "value": f"{curr}{report.cleaned_total_revenue:,.2f}", "sub": "Valid Revenue = Quantity * UnitPrice"},
    ]
)

st.markdown("<div style='height:0.75rem;'></div>", unsafe_allow_html=True)

tab_impact, tab_missing, tab_flagged, tab_cleaned = st.tabs(
    [
        "Rule Impact Breakdown",
        "Missing Values & Types (Before vs. After)",
        "Flagged / Removed Records Sample",
        "Cleaned Data Preview",
    ]
)

with tab_impact:
    breakdown_rows = [
        {"Rule / Check": "Exact Duplicate Records", "Records Impacted": report.duplicates_removed},
        {"Rule / Check": "Missing or Non-Numeric Quantity / UnitPrice", "Records Impacted": report.non_numeric_or_missing_core_removed},
        {"Rule / Check": "Cancelled Credit-Note Invoices ('C*')", "Records Impacted": report.cancelled_invoices_removed},
        {"Rule / Check": "Non-Positive Quantity (<= 0)", "Records Impacted": report.invalid_quantity_removed},
        {"Rule / Check": "Invalid UnitPrice (<= 0)", "Records Impacted": report.invalid_price_removed},
        {"Rule / Check": "Invalid / Unparseable InvoiceDate", "Records Impacted": report.invalid_dates_removed},
        {"Rule / Check": "Missing Product Description", "Records Impacted": report.missing_description_removed},
        {"Rule / Check": "Missing CustomerID Detected", "Records Impacted": report.missing_customer_id_detected},
        {"Rule / Check": "Missing CustomerID Removed", "Records Impacted": report.missing_customer_id_removed},
    ]
    st.dataframe(pd.DataFrame(breakdown_rows), use_container_width=True, hide_index=True)

    if report.applied_rules:
        st.markdown("**Cleaning Pipeline Execution Steps**")
        for idx, step in enumerate(report.applied_rules, start=1):
            st.markdown(f"{idx}. {step}")

with tab_missing:
    all_cols = list(dict.fromkeys(list(report.missing_before.keys()) + list(report.missing_after.keys())))
    compare_rows = [
        {
            "Column": col,
            "Dtype Before": report.dtypes_before.get(col, "-"),
            "Dtype After": report.dtypes_after.get(col, "-"),
            "Missing Before": report.missing_before.get(col, 0),
            "Missing After": report.missing_after.get(col, 0),
        }
        for col in all_cols
    ]
    st.dataframe(pd.DataFrame(compare_rows), use_container_width=True, hide_index=True)

with tab_flagged:
    if flagged_df.empty:
        st.success("No records were flagged for removal under the selected cleaning rules.")
    else:
        st.caption(f"Showing up to {len(flagged_df):,} sample records flagged for removal:")
        st.dataframe(flagged_df, use_container_width=True, height=340)

with tab_cleaned:
    st.caption(f"Showing first 100 of {len(preview_df):,} cleaned records:")
    st.dataframe(preview_df.head(100), use_container_width=True, height=340)

st.divider()
col_apply, col_csv, col_xlsx = st.columns([2, 1, 1])

with col_apply:
    if st.button("Apply Cleaning & Save to Active Dataset", type="primary", use_container_width=True):
        with st.spinner("Applying cleaning rules and updating SQLite database..."):
            cleaned_df, final_report = clean_retail_data(source_df, config=config)
            st.session_state["active_df"] = cleaned_df
            st.session_state["cleaning_report"] = final_report.to_dict()

            active_meta = st.session_state.get("active_dataset_meta")
            if active_meta and active_meta.get("id"):
                try:
                    update_dataset_cleaning(
                        dataset_id=int(active_meta["id"]),
                        cleaned_df=cleaned_df,
                        cleaning_report=final_report.to_dict(),
                        cleaning_status="Cleaned",
                    )
                    updated_list = [d for d in list_datasets() if int(d["id"]) == int(active_meta["id"])]
                    if updated_list:
                        st.session_state["active_dataset_meta"] = updated_list[0]
                except DatabaseError as exc:
                    st.error(f"Database update failed: {exc}")
        st.success(
            f"Cleaning applied: {final_report.cleaned_rows:,} records saved "
            f"({final_report.rows_removed:,} removed, {final_report.retention_rate_pct:.2f}% retained)."
        )
        st.rerun()

with col_csv:
    st.download_button(
        label="Download Cleaned CSV",
        data=export_cleaned_csv_bytes(preview_df),
        file_name="retaillens_cleaned.csv",
        mime="text/csv",
        use_container_width=True,
    )

with col_xlsx:
    st.download_button(
        label="Download Cleaned Excel",
        data=export_cleaned_excel_bytes(preview_df),
        file_name="retaillens_cleaned.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
