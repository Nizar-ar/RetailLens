"""Customer Intelligence, Repeat Buyer Analysis, and RFM Segmentation for RetailLens."""

from __future__ import annotations

import streamlit as st

from src.analytics import (
    compute_customer_summary,
    compute_repeat_customer_analysis,
    compute_rfm_segmentation,
)
from src.report_generator import export_cleaned_csv_bytes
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
    plot_customer_purchasing_analysis,
    plot_repeat_vs_onetime,
    plot_rfm_scatter,
    plot_rfm_segments,
)

configure_page("Customer Analytics")
render_sidebar_brand_and_status()

render_page_header(
    title="Customer Intelligence & RFM Segmentation",
    subtitle="Cohort retention behavior, repeat buyer revenue share, and quantile-based RFM scoring",
    badge_text="RFM Engine",
)

df = get_active_dataframe()
if df.empty:
    render_uci_onboarding_prompt()
    st.stop()

if "CustomerID" not in df.columns:
    st.warning("The active dataset does not include a CustomerID column, which is required for customer analytics.")
    st.stop()

curr = get_currency_symbol()

with st.spinner("Computing customer metrics and RFM segments..."):
    customer_df = compute_customer_summary(df)
    repeat_stats = compute_repeat_customer_analysis(df)
    rfm_df, segment_df = compute_rfm_segmentation(df)

if customer_df.empty:
    st.warning(
        "No identified CustomerID records were found (all rows may be marked as 'Guest / Unregistered'). "
        "Re-run cleaning or upload a dataset with customer identifiers."
    )
    st.stop()

top_spend = float(customer_df["TotalSpend"].iloc[0]) if not customer_df.empty else 0.0
top_cust_id = str(customer_df["CustomerID"].iloc[0]) if not customer_df.empty else "N/A"
avg_clv = float(customer_df["TotalSpend"].mean()) if not customer_df.empty else 0.0

render_kpi_cards(
    [
        {
            "label": "Identified Customers",
            "value": f"{repeat_stats['total_identified_customers']:,}",
            "sub": f"Avg Gross Spend: {curr}{avg_clv:,.2f}",
        },
        {
            "label": "Repeat Customer Rate",
            "value": f"{repeat_stats['repeat_rate_pct']:.2f}%",
            "sub": f"{repeat_stats['repeat_customers']:,} repeat vs {repeat_stats['one_time_customers']:,} one-time",
        },
        {
            "label": "Repeat Revenue Share",
            "value": f"{repeat_stats['repeat_revenue_share_pct']:.2f}%",
            "sub": f"{curr}{repeat_stats['repeat_revenue']:,.2f} from repeat buyers",
        },
        {
            "label": "Top Customer Spend",
            "value": f"{curr}{top_spend:,.2f}",
            "sub": f"Customer ID: {top_cust_id}",
        },
    ]
)

st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

col_m1, col_m2 = st.columns(2)
with col_m1:
    render_info_panel(
        "RFM Methodology Explained",
        "Recency (R): days since a customer's most recent order (lower is better). "
        "Frequency (F): distinct orders placed. Monetary (M): cumulative gross spend. "
        "Customers are scored 1-5 per dimension using quantiles and grouped into actionable CRM segments.",
    )
with col_m2:
    render_info_panel(
        "Repeat Customer Definition",
        "Customers with 2 or more distinct invoices are classified as Repeat Customers; "
        "those with exactly 1 invoice are One-Time Buyers. Guest/missing CustomerID rows are excluded from customer-level cohorts.",
    )

tab_rfm, tab_repeat, tab_top = st.tabs(["RFM Segmentation", "Repeat Customer Analysis", "Top Customers Leaderboard"])

with tab_rfm:
    if rfm_df.empty or segment_df.empty:
        st.info("InvoiceDate and CustomerID are both required for RFM segmentation.")
    else:
        col_r1, col_r2 = st.columns(2)
        with col_r1:
            st.plotly_chart(plot_rfm_segments(segment_df, currency_symbol=curr), use_container_width=True)
        with col_r2:
            st.plotly_chart(plot_rfm_scatter(rfm_df, currency_symbol=curr), use_container_width=True)

        st.markdown("**Segment Performance Summary**")
        st.dataframe(segment_df, use_container_width=True, hide_index=True)

        st.divider()
        selected_segment = st.selectbox(
            "Inspect Customers by Segment",
            options=["All Segments"] + segment_df["Segment"].tolist(),
        )
        display_rfm = rfm_df if selected_segment == "All Segments" else rfm_df.loc[rfm_df["Segment"] == selected_segment]
        st.dataframe(display_rfm.head(250), use_container_width=True, hide_index=True)
        st.download_button(
            label="Export RFM Segmentation CSV",
            data=export_cleaned_csv_bytes(display_rfm),
            file_name="retaillens_rfm_segments.csv",
            mime="text/csv",
        )

with tab_repeat:
    breakdown_df = repeat_stats["breakdown_df"]
    if breakdown_df.empty:
        st.info("No repeat customer metrics available.")
    else:
        col_rep1, col_rep2 = st.columns([1, 1])
        with col_rep1:
            st.plotly_chart(plot_repeat_vs_onetime(breakdown_df, currency_symbol=curr), use_container_width=True)
        with col_rep2:
            st.markdown("**Repeat vs. One-Time Buyer Breakdown**")
            st.dataframe(breakdown_df, use_container_width=True, hide_index=True)

with tab_top:
    st.plotly_chart(plot_customer_purchasing_analysis(customer_df, currency_symbol=curr), use_container_width=True)
    search_id = st.text_input("Filter by CustomerID (exact or partial match)", value="")
    table_df = customer_df
    if search_id.strip():
        table_df = customer_df.loc[customer_df["CustomerID"].str.contains(search_id.strip(), case=False, na=False)]
    st.dataframe(table_df.head(200), use_container_width=True, hide_index=True)
