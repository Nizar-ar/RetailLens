"""Dataset Registry & Management page for RetailLens."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from src.analytics import compute_kpis
from src.config import UCI_DATASET_URL
from src.database import (
    DatabaseError,
    delete_dataset,
    init_db,
    list_datasets,
    load_dataset_transactions,
    set_active_dataset,
)
from src.report_generator import export_cleaned_csv_bytes, export_cleaned_excel_bytes
from src.ui_components import (
    configure_page,
    get_currency_symbol,
    render_info_panel,
    render_kpi_cards,
    render_page_header,
    render_sidebar_brand_and_status,
)

configure_page("Dataset Manager")
init_db()
render_sidebar_brand_and_status()

render_page_header(
    title="Dataset Manager",
    subtitle="Inspect persisted datasets, track cleaning status, switch active workspaces, and export clean files",
    badge_text="SQLite Registry",
)

curr = get_currency_symbol()
datasets = list_datasets()

if not datasets:
    st.info("No datasets are currently stored in the local SQLite database.")
    render_info_panel(
        "Import Real Retail Data",
        f"Download the UCI Online Retail dataset from {UCI_DATASET_URL} and upload it via the Home page. "
        "RetailLens will validate, clean, and store it here for persistent multi-page analytics.",
    )
    st.stop()

total_records = sum(int(d.get("cleaned_rows", 0)) for d in datasets)
cleaned_count = sum(1 for d in datasets if str(d.get("cleaning_status", "")).lower() == "cleaned")
active_ds = next((d for d in datasets if int(d.get("is_active", 0)) == 1), datasets[0])

render_kpi_cards(
    [
        {"label": "Registered Datasets", "value": f"{len(datasets)}", "sub": "Stored in SQLite database"},
        {"label": "Cleaned Datasets", "value": f"{cleaned_count} / {len(datasets)}", "sub": "Validated & standardized"},
        {"label": "Total Stored Records", "value": f"{total_records:,}", "sub": "Across all persisted datasets"},
        {"label": "Active Workspace", "value": str(active_ds["name"])[:20], "sub": f"ID #{active_ds['id']} | {active_ds['file_format']}"},
    ]
)

st.markdown("<div style='height:0.75rem;'></div>", unsafe_allow_html=True)
st.subheader("Persisted Datasets Inventory")

summary_rows = []
for ds in datasets:
    summary_rows.append(
        {
            "ID": ds["id"],
            "Dataset Name": ds["name"],
            "File Name": ds["file_name"],
            "Format": ds["file_format"],
            "Raw Records": ds["raw_rows"],
            "Stored Records": ds["cleaned_rows"],
            "Cleaning Status": ds["cleaning_status"],
            "Date Range": f"{ds.get('date_min') or 'N/A'} -> {ds.get('date_max') or 'N/A'}",
            f"Revenue ({curr})": round(float(ds.get("total_revenue") or 0.0), 2),
            "Upload Date": ds["uploaded_at"],
            "Active": "Yes" if ds.get("is_active") == 1 else "No",
        }
    )

st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

st.divider()
st.subheader("Dataset Actions & Summary Inspector")

ds_options = {int(d["id"]): f"#{d['id']} - {d['name']} ({d['cleaned_rows']:,} rows)" for d in datasets}
selected_id = st.selectbox(
    "Select a dataset to inspect or manage",
    options=list(ds_options.keys()),
    format_func=lambda i: ds_options[i],
)
selected_meta = next(d for d in datasets if int(d["id"]) == selected_id)

col_a1, col_a2, col_a3 = st.columns(3)
with col_a1:
    if st.button("Set as Active Dataset", type="primary", use_container_width=True):
        try:
            set_active_dataset(selected_id)
            st.session_state["active_dataset_meta"] = selected_meta
            st.session_state["active_df"] = load_dataset_transactions(selected_id)
            st.session_state["raw_df"] = None
            st.success(f"Activated dataset '{selected_meta['name']}' (#{selected_id}).")
            st.rerun()
        except DatabaseError as exc:
            st.error(str(exc))

with col_a2:
    if st.button("Load Dataset Summary & Export Options", use_container_width=True):
        st.session_state["inspect_ds_id"] = selected_id

with col_a3:
    confirm_del = st.checkbox("Confirm deletion", key=f"confirm_del_{selected_id}")
    if st.button("Delete Dataset", disabled=not confirm_del, use_container_width=True):
        try:
            delete_dataset(selected_id)
            st.session_state.pop("active_df", None)
            st.session_state.pop("active_dataset_meta", None)
            st.session_state.pop("raw_df", None)
            st.success(f"Deleted dataset #{selected_id}.")
            st.rerun()
        except DatabaseError as exc:
            st.error(str(exc))

# Show detailed dataset summary & export for selected or active dataset
inspect_id = st.session_state.get("inspect_ds_id", selected_id)
if inspect_id in ds_options:
    meta_to_inspect = next(d for d in datasets if int(d["id"]) == inspect_id)
    with st.spinner("Loading dataset summary from SQLite..."):
        ds_df = load_dataset_transactions(inspect_id)
        kpis = compute_kpis(ds_df)

    st.markdown(f"#### Summary for: {meta_to_inspect['name']} (#{inspect_id})")
    render_kpi_cards(
        [
            {"label": "Gross Revenue", "value": f"{curr}{kpis.total_revenue:,.2f}", "sub": f"{kpis.total_transactions:,} rows"},
            {"label": "Orders", "value": f"{kpis.total_orders:,}", "sub": f"AOV: {curr}{kpis.average_order_value:,.2f}"},
            {"label": "Customers", "value": f"{kpis.total_customers:,}", "sub": "Identified CustomerIDs"},
            {"label": "Products", "value": f"{kpis.total_products:,}", "sub": f"Units: {kpis.total_quantity_sold:,.0f}"},
        ]
    )

    if meta_to_inspect.get("cleaning_report_json"):
        try:
            rep = json.loads(meta_to_inspect["cleaning_report_json"])
            with st.expander("Stored Cleaning Audit Report", expanded=False):
                st.json(rep)
        except json.JSONDecodeError:
            pass

    if not ds_df.empty:
        st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
        dl1, dl2 = st.columns(2)
        with dl1:
            st.download_button(
                label="Download Dataset CSV",
                data=export_cleaned_csv_bytes(ds_df),
                file_name=f"{meta_to_inspect['name'].lower().replace(' ', '_')}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with dl2:
            st.download_button(
                label="Download Dataset Excel (.xlsx)",
                data=export_cleaned_excel_bytes(ds_df, kpis=kpis),
                file_name=f"{meta_to_inspect['name'].lower().replace(' ', '_')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
