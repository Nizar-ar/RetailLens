"""Tests for Plotly chart builders and Streamlit multi-page execution via AppTest."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from streamlit.testing.v1 import AppTest

from src.analytics import (
    compute_country_performance,
    compute_customer_summary,
    compute_hourly_sales,
    compute_monthly_trends,
    compute_repeat_customer_analysis,
    compute_revenue_over_time,
    compute_rfm_segmentation,
    compute_top_products,
    compute_weekday_sales,
)
from src.visualizations import (
    plot_country_distribution,
    plot_customer_purchasing_analysis,
    plot_hourly_sales,
    plot_mom_growth,
    plot_monthly_trends,
    plot_product_performance_scatter,
    plot_repeat_vs_onetime,
    plot_revenue_over_time,
    plot_rfm_scatter,
    plot_rfm_segments,
    plot_top_countries,
    plot_top_products,
    plot_weekday_sales,
)

BASE_DIR = Path(__file__).resolve().parent.parent


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "InvoiceNo": ["1001", "1002", "1003", "1004", "1005"],
            "StockCode": ["S1", "S2", "S1", "S3", "S2"],
            "Description": ["Widget Alpha", "Widget Beta", "Widget Alpha", "Widget Gamma", "Widget Beta"],
            "Quantity": [2, 4, 3, 1, 5],
            "InvoiceDate": pd.to_datetime(
                [
                    "2025-01-05 09:00:00",
                    "2025-01-14 11:00:00",
                    "2025-02-03 14:00:00",
                    "2025-02-19 16:00:00",
                    "2025-03-10 10:00:00",
                ]
            ),
            "UnitPrice": [15.0, 20.0, 15.0, 50.0, 20.0],
            "CustomerID": ["101", "102", "101", "103", "101"],
            "Country": ["United Kingdom", "France", "United Kingdom", "Germany", "United Kingdom"],
            "Revenue": [30.0, 80.0, 45.0, 50.0, 100.0],
        }
    )


def test_all_visualizations_return_figures_populated_and_empty() -> None:
    df = _sample_df()
    time_df = compute_revenue_over_time(df)
    monthly_df = compute_monthly_trends(df)
    top_prod = compute_top_products(df)
    country_df = compute_country_performance(df)
    weekday_df = compute_weekday_sales(df)
    hourly_df = compute_hourly_sales(df)
    cust_df = compute_customer_summary(df)
    repeat_stats = compute_repeat_customer_analysis(df)
    rfm_df, seg_df = compute_rfm_segmentation(df)

    figs = [
        plot_revenue_over_time(time_df),
        plot_monthly_trends(monthly_df),
        plot_mom_growth(monthly_df),
        plot_top_products(top_prod),
        plot_product_performance_scatter(top_prod),
        plot_top_countries(country_df),
        plot_country_distribution(country_df),
        plot_weekday_sales(weekday_df),
        plot_hourly_sales(hourly_df),
        plot_customer_purchasing_analysis(cust_df),
        plot_rfm_segments(seg_df),
        plot_rfm_scatter(rfm_df),
        plot_repeat_vs_onetime(repeat_stats["breakdown_df"]),
        plot_revenue_over_time(pd.DataFrame()),
        plot_monthly_trends(pd.DataFrame()),
        plot_top_products(pd.DataFrame()),
        plot_rfm_segments(pd.DataFrame()),
    ]
    assert all(isinstance(fig, go.Figure) for fig in figs)


def test_streamlit_pages_render_without_exceptions_with_active_df() -> None:
    sample = _sample_df()
    page_paths = [
        BASE_DIR / "app.py",
        BASE_DIR / "pages" / "1_Dashboard.py",
        BASE_DIR / "pages" / "2_Data_Cleaning.py",
        BASE_DIR / "pages" / "3_Sales_Analytics.py",
        BASE_DIR / "pages" / "4_Customer_Analytics.py",
        BASE_DIR / "pages" / "5_Dataset_Manager.py",
        BASE_DIR / "pages" / "6_SQL_Explorer.py",
    ]
    for page in page_paths:
        at = AppTest.from_file(str(page), default_timeout=20)
        at.session_state["active_df"] = sample
        at.session_state["raw_df"] = sample
        at.session_state["active_dataset_meta"] = {
            "id": 999,
            "name": "Test Session Dataset",
            "file_name": "test.csv",
            "file_format": "CSV",
            "cleaning_status": "Cleaned",
            "cleaned_rows": len(sample),
            "date_min": "2025-01-05",
            "date_max": "2025-03-10",
        }
        at.run()
        assert not at.exception, f"Page {page.name} raised exception: {at.exception}"
