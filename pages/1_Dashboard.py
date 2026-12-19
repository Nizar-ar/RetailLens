"""Executive Business Intelligence Dashboard for RetailLens."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.analytics import (
    apply_filters,
    compute_country_performance,
    compute_customer_summary,
    compute_kpis,
    compute_monthly_trends,
    compute_repeat_customer_analysis,
    compute_revenue_over_time,
    compute_rfm_segmentation,
    compute_top_products,
    compute_weekday_sales,
)
from src.report_generator import (
    export_cleaned_csv_bytes,
    export_cleaned_excel_bytes,
    export_pdf_report_bytes,
)
from src.ui_components import (
    configure_page,
    get_active_dataframe,
    get_currency_symbol,
    render_kpi_cards,
    render_page_header,
    render_sidebar_brand_and_status,
    render_uci_onboarding_prompt,
)
from src.visualizations import (
    plot_country_distribution,
    plot_customer_purchasing_analysis,
    plot_monthly_trends,
    plot_product_performance_scatter,
    plot_revenue_over_time,
    plot_top_countries,
    plot_top_products,
    plot_weekday_sales,
)

configure_page("Executive Dashboard")
render_sidebar_brand_and_status()

render_page_header(
    title="Executive BI Dashboard",
    subtitle="Interactive revenue, geographic, product, and customer performance overview",
    badge_text="Live Filtered View",
)

df = get_active_dataframe()
if df.empty:
    render_uci_onboarding_prompt()
    st.stop()

curr = get_currency_symbol()
active_meta = st.session_state.get("active_dataset_meta", {})
dataset_name = str(active_meta.get("name", "RetailLens Dataset"))

# Interactive Sidebar Filters
with st.sidebar:
    st.divider()
    st.subheader("Dashboard Filters")

    date_range = None
    if "InvoiceDate" in df.columns:
        parsed_dates = pd.to_datetime(df["InvoiceDate"], errors="coerce").dropna()
        if not parsed_dates.empty:
            min_date = parsed_dates.min().date()
            max_date = parsed_dates.max().date()
            selected_dates = st.date_input(
                "Date Range",
                value=(min_date, max_date),
                min_value=min_date,
                max_value=max_date,
            )
            if isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 2:
                date_range = (selected_dates[0], selected_dates[1])

    selected_countries: list[str] = []
    if "Country" in df.columns:
        country_opts = sorted(df["Country"].dropna().astype(str).unique().tolist())
        selected_countries = st.multiselect("Country", options=country_opts, default=[])

    selected_products: list[str] = []
    if "Description" in df.columns:
        # Sort by frequency/revenue order for quick discoverability
        prod_opts = (
            df["Description"].dropna().astype(str).value_counts().index.tolist()
        )
        selected_products = st.multiselect(
            "Product",
            options=prod_opts[:500],
            default=[],
            help="Showing top 500 products by transaction count for fast selection.",
        )

    selected_customers: list[str] = []
    if "CustomerID" in df.columns:
        cust_opts = (
            df["CustomerID"]
            .dropna()
            .astype(str)
            .loc[lambda s: s != "Guest / Unregistered"]
            .value_counts()
            .index.tolist()
        )
        selected_customers = st.multiselect(
            "Customer",
            options=cust_opts[:500],
            default=[],
            help="Showing top 500 active customers by transaction count.",
        )

with st.spinner("Updating dashboard metrics and visualizations..."):
    filtered_df = apply_filters(
        df,
        date_range=date_range,
        countries=selected_countries or None,
        products=selected_products or None,
        customers=selected_customers or None,
    )

if filtered_df.empty:
    st.warning("No transactions match the selected filter combination. Adjust your filters in the sidebar.")
    st.stop()

kpis = compute_kpis(filtered_df)

# 6 Core KPI Cards
render_kpi_cards(
    [
        {"label": "Total Revenue", "value": f"{curr}{kpis.total_revenue:,.2f}", "sub": f"{kpis.total_transactions:,} line items"},
        {"label": "Total Orders", "value": f"{kpis.total_orders:,}", "sub": "Unique invoice transactions"},
        {"label": "Total Customers", "value": f"{kpis.total_customers:,}", "sub": "Identified customer accounts"},
        {"label": "Total Products", "value": f"{kpis.total_products:,}", "sub": "Distinct SKUs / products"},
        {"label": "Average Order Value", "value": f"{curr}{kpis.average_order_value:,.2f}", "sub": "Gross revenue / total orders"},
        {"label": "Total Quantity Sold", "value": f"{kpis.total_quantity_sold:,.0f}", "sub": "Cumulative units purchased"},
    ]
)

st.caption(
    "Note: Revenue figures represent gross sales (`Quantity * UnitPrice`). "
    "Profit and margin metrics are omitted because unit cost data is absent from the transaction schema."
)

# Time-series visualizations
st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
col_t1, col_t2 = st.columns(2)
with col_t1:
    granularity = st.radio(
        "Revenue Trajectory Granularity",
        options=["Daily", "Weekly", "Monthly"],
        horizontal=True,
        label_visibility="collapsed",
    )
    time_df = compute_revenue_over_time(filtered_df, granularity=granularity)
    if not time_df.empty:
        st.plotly_chart(plot_revenue_over_time(time_df, currency_symbol=curr), use_container_width=True)
    else:
        st.info("InvoiceDate is unavailable for time-series trajectory.")

with col_t2:
    st.markdown("<div style='height:2.2rem;'></div>", unsafe_allow_html=True)
    monthly_df = compute_monthly_trends(filtered_df)
    if not monthly_df.empty:
        st.plotly_chart(plot_monthly_trends(monthly_df, currency_symbol=curr), use_container_width=True)
    else:
        st.info("InvoiceDate is unavailable for monthly sales trends.")

# Product visualizations
top_products_df = compute_top_products(filtered_df, top_n=10, sort_by="Revenue")
top_products_25 = compute_top_products(filtered_df, top_n=25, sort_by="Revenue")

col_p1, col_p2 = st.columns(2)
with col_p1:
    if not top_products_df.empty:
        st.plotly_chart(plot_top_products(top_products_df, metric="Revenue", currency_symbol=curr), use_container_width=True)
    else:
        st.info("Product description/SKU columns unavailable.")

with col_p2:
    if not top_products_25.empty:
        st.plotly_chart(plot_product_performance_scatter(top_products_25, currency_symbol=curr), use_container_width=True)
    else:
        st.info("Insufficient product columns for performance matrix.")

# Geographic visualizations
country_df = compute_country_performance(filtered_df)
col_c1, col_c2 = st.columns(2)
with col_c1:
    if not country_df.empty:
        st.plotly_chart(plot_top_countries(country_df, currency_symbol=curr), use_container_width=True)
    else:
        st.info("Country column unavailable.")

with col_c2:
    if not country_df.empty:
        st.plotly_chart(plot_country_distribution(country_df, currency_symbol=curr), use_container_width=True)
    else:
        st.info("Country column unavailable.")

# Weekday & Customer purchasing visualizations
col_w1, col_w2 = st.columns(2)
with col_w1:
    weekday_df = compute_weekday_sales(filtered_df)
    if not weekday_df.empty:
        st.plotly_chart(plot_weekday_sales(weekday_df, currency_symbol=curr), use_container_width=True)
    else:
        st.info("InvoiceDate unavailable for weekday analysis.")

with col_w2:
    customer_df = compute_customer_summary(filtered_df)
    if not customer_df.empty:
        st.plotly_chart(plot_customer_purchasing_analysis(customer_df, currency_symbol=curr), use_container_width=True)
    else:
        st.info("CustomerID column unavailable or contains only guest orders.")

# Quick Export Bar
st.divider()
st.subheader("Export Filtered View & Executive Report")
exp_c1, exp_c2, exp_c3 = st.columns(3)

with exp_c1:
    st.download_button(
        label="Download Filtered CSV",
        data=export_cleaned_csv_bytes(filtered_df),
        file_name=f"{dataset_name.lower().replace(' ', '_')}_filtered.csv",
        mime="text/csv",
        use_container_width=True,
    )

with exp_c2:
    st.download_button(
        label="Download Filtered Excel (.xlsx)",
        data=export_cleaned_excel_bytes(filtered_df, kpis=kpis),
        file_name=f"{dataset_name.lower().replace(' ', '_')}_filtered.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

with exp_c3:
    repeat_stats = compute_repeat_customer_analysis(filtered_df)
    _, segment_df = compute_rfm_segmentation(filtered_df)
    pdf_bytes = export_pdf_report_bytes(
        dataset_name=dataset_name,
        kpis=kpis,
        monthly_df=monthly_df,
        top_products_df=top_products_df,
        country_df=country_df,
        repeat_stats=repeat_stats,
        segment_df=segment_df,
        cleaning_report=st.session_state.get("cleaning_report"),
        currency_symbol=curr,
    )
    st.download_button(
        label="Download Executive PDF Report",
        data=pdf_bytes,
        file_name=f"{dataset_name.lower().replace(' ', '_')}_report.pdf",
        mime="application/pdf",
        use_container_width=True,
    )
