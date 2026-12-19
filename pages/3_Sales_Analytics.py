"""Advanced Sales Trends, MoM Growth, and Product Performance Analytics for RetailLens."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.analytics import (
    compute_country_performance,
    compute_hourly_sales,
    compute_kpis,
    compute_monthly_trends,
    compute_product_pareto,
    compute_repeat_customer_analysis,
    compute_rfm_segmentation,
    compute_top_products,
    compute_weekday_sales,
)
from src.report_generator import (
    export_analytical_summary_excel,
    export_analytical_summary_markdown,
    export_pdf_report_bytes,
)
from src.ui_components import (
    configure_page,
    get_active_dataframe,
    get_currency_symbol,
    render_info_panel,
    render_kpi_cards,
    render_page_header,
    render_sidebar_brand_and_status,
    render_uci_onboarding_prompt,
)
from src.visualizations import (
    plot_hourly_sales,
    plot_mom_growth,
    plot_monthly_trends,
    plot_top_products,
    plot_weekday_sales,
)

configure_page("Sales Analytics")
render_sidebar_brand_and_status()

render_page_header(
    title="Sales & Product Analytics",
    subtitle="Month-over-Month growth, Average Order Value trends, Pareto concentration, and product performance",
    badge_text="Commercial Intelligence",
)

df = get_active_dataframe()
if df.empty:
    render_uci_onboarding_prompt()
    st.stop()

curr = get_currency_symbol()
active_meta = st.session_state.get("active_dataset_meta", {})
dataset_name = str(active_meta.get("name", "RetailLens Dataset"))

kpis = compute_kpis(df)
monthly_df = compute_monthly_trends(df)
weekday_df = compute_weekday_sales(df)
hourly_df = compute_hourly_sales(df)
top_rev_products = compute_top_products(df, top_n=15, sort_by="Revenue")
top_qty_products = compute_top_products(df, top_n=15, sort_by="Quantity")
pareto_df = compute_product_pareto(df)
country_df = compute_country_performance(df)

latest_mom = None
avg_mom = None
best_month = "N/A"
if not monthly_df.empty:
    valid_mom = monthly_df["MoM_Growth_Pct"].dropna()
    if not valid_mom.empty:
        latest_mom = float(valid_mom.iloc[-1])
        avg_mom = float(valid_mom.mean())
    best_row = monthly_df.loc[monthly_df["Revenue"].idxmax()]
    best_month = f"{best_row['Month']} ({curr}{best_row['Revenue']:,.0f})"

render_kpi_cards(
    [
        {"label": "Gross Revenue", "value": f"{curr}{kpis.total_revenue:,.2f}", "sub": "No cost column; gross sales only"},
        {"label": "Average Order Value", "value": f"{curr}{kpis.average_order_value:,.2f}", "sub": f"Across {kpis.total_orders:,} orders"},
        {
            "label": "Latest MoM Growth",
            "value": f"{latest_mom:+.2f}%" if latest_mom is not None else "N/A",
            "sub": f"Mean MoM: {avg_mom:+.2f}%" if avg_mom is not None else "Requires 2+ months",
        },
        {"label": "Peak Sales Month", "value": best_month, "sub": "Highest monthly gross revenue"},
    ]
)

st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

col_exp1, col_exp2 = st.columns(2)
with col_exp1:
    render_info_panel(
        "Metric Methodology: MoM Growth & AOV",
        "Month-over-Month (MoM) Growth measures the percentage change in gross revenue compared to the prior calendar month: "
        "((Current Month - Previous Month) / Previous Month) * 100. Average Order Value (AOV) divides total gross revenue by unique InvoiceNo count.",
    )
with col_exp2:
    render_info_panel(
        "Metric Scope: Gross Revenue Only",
        "Because standard retail transaction exports do not provide unit cost (COGS) or fulfillment expenses, "
        "RetailLens intentionally reports gross revenue and never fabricates profit or margin figures.",
    )

tab_trends, tab_products, tab_cadence, tab_export = st.tabs(
    ["Monthly & MoM Growth", "Product Performance & ABC Pareto", "Weekday & Hourly Cadence", "Analytical Summary Exports"]
)

with tab_trends:
    if not monthly_df.empty:
        col_m1, col_m2 = st.columns(2)
        with col_m1:
            st.plotly_chart(plot_monthly_trends(monthly_df, currency_symbol=curr), use_container_width=True)
        with col_m2:
            st.plotly_chart(plot_mom_growth(monthly_df), use_container_width=True)

        st.markdown("**Monthly Performance Ledger**")
        st.dataframe(monthly_df, use_container_width=True, hide_index=True)
    else:
        st.info("InvoiceDate is required for monthly trend and MoM growth analysis.")

with tab_products:
    if not top_rev_products.empty:
        metric_choice = st.radio("Rank Products By", options=["Revenue", "Quantity"], horizontal=True)
        chosen_df = top_rev_products if metric_choice == "Revenue" else top_qty_products
        st.plotly_chart(
            plot_top_products(chosen_df.head(10), metric=metric_choice, currency_symbol=curr),
            use_container_width=True,
        )

        if not pareto_df.empty:
            abc_summary = (
                pareto_df.groupby("ABC_Tier", as_index=False)
                .agg(Products=("Description", "count"), Revenue=("Revenue", "sum"))
            )
            abc_summary["Revenue"] = abc_summary["Revenue"].round(2)
            st.markdown("**ABC Revenue Concentration (Pareto Breakdown)**")
            st.caption(
                "Tier A products generate the top 80% of cumulative revenue; Tier B accounts for the next 15%; Tier C represents the long tail (bottom 5%)."
            )
            st.dataframe(abc_summary, use_container_width=True, hide_index=True)

        st.markdown(f"**Top 15 Products by {metric_choice}**")
        st.dataframe(chosen_df, use_container_width=True, hide_index=True)
    else:
        st.info("Product description or SKU columns are required for product performance analysis.")

with tab_cadence:
    col_c1, col_c2 = st.columns(2)
    with col_c1:
        if not weekday_df.empty:
            st.plotly_chart(plot_weekday_sales(weekday_df, currency_symbol=curr), use_container_width=True)
        else:
            st.info("InvoiceDate unavailable for weekday breakdown.")
    with col_c2:
        if not hourly_df.empty:
            st.plotly_chart(plot_hourly_sales(hourly_df, currency_symbol=curr), use_container_width=True)
        else:
            st.info("InvoiceDate unavailable for hourly cadence.")

with tab_export:
    st.markdown("**Export Analytical Summary Packages**")
    repeat_stats = compute_repeat_customer_analysis(df)
    _, segment_df = compute_rfm_segmentation(df)

    c_e1, c_e2, c_e3 = st.columns(3)
    with c_e1:
        excel_bytes = export_analytical_summary_excel(
            kpis=kpis,
            monthly_df=monthly_df,
            top_products_df=top_rev_products,
            country_df=country_df,
            segment_df=segment_df,
        )
        st.download_button(
            label="Download Analytical Workbook (.xlsx)",
            data=excel_bytes,
            file_name=f"{dataset_name.lower().replace(' ', '_')}_summary.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    with c_e2:
        md_text = export_analytical_summary_markdown(
            dataset_name=dataset_name,
            kpis=kpis,
            monthly_df=monthly_df,
            top_products_df=top_rev_products,
            country_df=country_df,
            repeat_stats=repeat_stats,
            cleaning_report=st.session_state.get("cleaning_report"),
            currency_symbol=curr,
        )
        st.download_button(
            label="Download Executive Summary (.md)",
            data=md_text.encode("utf-8"),
            file_name=f"{dataset_name.lower().replace(' ', '_')}_summary.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with c_e3:
        pdf_bytes = export_pdf_report_bytes(
            dataset_name=dataset_name,
            kpis=kpis,
            monthly_df=monthly_df,
            top_products_df=top_rev_products,
            country_df=country_df,
            repeat_stats=repeat_stats,
            segment_df=segment_df,
            cleaning_report=st.session_state.get("cleaning_report"),
            currency_symbol=curr,
        )
        st.download_button(
            label="Download Executive PDF Report (.pdf)",
            data=pdf_bytes,
            file_name=f"{dataset_name.lower().replace(' ', '_')}_report.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
