"""Interactive Read-Only SQLite Analytical Explorer for RetailLens."""

from __future__ import annotations

import time

import streamlit as st

from src.database import DatabaseError, execute_read_query, get_sql_query_examples, init_db, list_datasets
from src.report_generator import export_cleaned_csv_bytes
from src.ui_components import (
    configure_page,
    render_info_panel,
    render_page_header,
    render_sidebar_brand_and_status,
)

configure_page("SQL Explorer")
init_db()
render_sidebar_brand_and_status()

render_page_header(
    title="SQL Analytical Explorer",
    subtitle="Query persisted retail transactions directly in SQLite using curated templates or custom SELECT statements",
    badge_text="Read-Only SQLite",
)

datasets = list_datasets()
active_meta = st.session_state.get("active_dataset_meta")
active_id = int(active_meta["id"]) if active_meta and active_meta.get("id") else (int(datasets[0]["id"]) if datasets else None)

examples = get_sql_query_examples(dataset_id=active_id)

col_left, col_right = st.columns([2, 1])
with col_left:
    selected_template = st.selectbox(
        "Analytical Query Presets",
        options=list(examples.keys()),
    )
with col_right:
    max_rows = st.number_input("Result Row Cap", min_value=50, max_value=10000, value=1000, step=100)

if st.session_state.get("sql_last_template") != selected_template:
    st.session_state["sql_editor_text"] = examples[selected_template]
    st.session_state["sql_last_template"] = selected_template

with st.expander("SQLite Schema Reference", expanded=False):
    st.markdown(
        """
        **`datasets`**: `id`, `name`, `file_name`, `file_format`, `uploaded_at`, `raw_rows`, `cleaned_rows`, `cleaning_status`, `date_min`, `date_max`, `total_revenue`, `is_active`  
        **`transactions`**: `id`, `dataset_id`, `invoice_no`, `stock_code`, `description`, `quantity`, `invoice_date`, `unit_price`, `customer_id`, `country`, `revenue`, `is_cleaned`
        """
    )

sql_query = st.text_area(
    "SQL Query Editor (Read-Only SELECT / WITH / PRAGMA)",
    key="sql_editor_text",
    height=265,
)

run_clicked = st.button("Execute SQL Query", type="primary")

if run_clicked or "sql_last_result" not in st.session_state:
    try:
        start_time = time.perf_counter()
        result_df = execute_read_query(sql_query, max_rows=int(max_rows))
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        st.session_state["sql_last_result"] = result_df
        st.session_state["sql_last_elapsed_ms"] = elapsed_ms
        st.session_state["sql_last_error"] = None
    except DatabaseError as exc:
        st.session_state["sql_last_error"] = str(exc)

if st.session_state.get("sql_last_error"):
    st.error(st.session_state["sql_last_error"])
    render_info_panel(
        "Read-Only Guardrail",
        "SQL Explorer enforces read-only execution via SQLite's authorizer. "
        "Data-modifying commands (INSERT, UPDATE, DELETE, DROP, ALTER) are blocked to protect persisted datasets.",
    )
elif "sql_last_result" in st.session_state:
    res_df = st.session_state["sql_last_result"]
    elapsed = st.session_state.get("sql_last_elapsed_ms", 0.0)
    st.success(f"Query executed in {elapsed:.1f} ms | Returned {len(res_df):,} row(s)")
    st.dataframe(res_df, use_container_width=True, height=380)
    if not res_df.empty:
        st.download_button(
            label="Download Query Result as CSV",
            data=export_cleaned_csv_bytes(res_df),
            file_name="retaillens_sql_result.csv",
            mime="text/csv",
        )
