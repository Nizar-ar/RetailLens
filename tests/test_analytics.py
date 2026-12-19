"""Tests for KPIs, time-series trends, repeat customer analysis, and RFM segmentation."""

from __future__ import annotations

import pandas as pd
import pytest

from src.analytics import (
    apply_filters,
    compute_country_performance,
    compute_kpis,
    compute_monthly_trends,
    compute_repeat_customer_analysis,
    compute_rfm_segmentation,
    compute_top_products,
    compute_weekday_sales,
)


def _sample_clean_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "InvoiceNo": ["INV1", "INV2", "INV3", "INV4", "INV5", "INV6"],
            "StockCode": ["S1", "S2", "S1", "S3", "S2", "S4"],
            "Description": ["Prod A", "Prod B", "Prod A", "Prod C", "Prod B", "Prod D"],
            "Quantity": [2, 5, 3, 1, 4, 2],
            "InvoiceDate": pd.to_datetime(
                [
                    "2025-01-05 10:00:00",
                    "2025-01-18 12:00:00",
                    "2025-02-02 14:00:00",
                    "2025-02-14 09:00:00",
                    "2025-03-03 16:00:00",
                    "2025-03-15 11:00:00",
                ]
            ),
            "UnitPrice": [10.0, 20.0, 10.0, 50.0, 20.0, 25.0],
            "CustomerID": ["C1", "C2", "C1", "C3", "C1", "Guest / Unregistered"],
            "Country": ["United Kingdom", "France", "United Kingdom", "Germany", "United Kingdom", "United Kingdom"],
        }
    )


def test_kpis_and_filters() -> None:
    df = _sample_clean_df()
    kpis = compute_kpis(df)

    # Revenues: 20 + 100 + 30 + 50 + 80 + 50 = 330
    assert kpis.total_revenue == pytest.approx(330.0)
    assert kpis.total_orders == 6
    assert kpis.total_customers == 3  # Guest / Unregistered excluded
    assert kpis.total_products == 4
    assert kpis.average_order_value == pytest.approx(55.0)
    assert kpis.total_quantity_sold == pytest.approx(17.0)

    filtered = apply_filters(df, countries=["France"])
    fr_kpis = compute_kpis(filtered)
    assert fr_kpis.total_revenue == pytest.approx(100.0)
    assert fr_kpis.total_orders == 1


def test_monthly_trends_and_mom_growth() -> None:
    df = _sample_clean_df()
    monthly = compute_monthly_trends(df)

    assert list(monthly["Month"]) == ["2025-01", "2025-02", "2025-03"]
    # Jan=120, Feb=80 (-33.33%), Mar=130 (+62.5%)
    assert monthly.loc[0, "Revenue"] == pytest.approx(120.0)
    assert pd.isna(monthly.loc[0, "MoM_Growth_Pct"])
    assert monthly.loc[1, "MoM_Growth_Pct"] == pytest.approx(-33.33, abs=0.01)
    assert monthly.loc[2, "MoM_Growth_Pct"] == pytest.approx(62.5, abs=0.01)


def test_top_products_country_and_weekday() -> None:
    df = _sample_clean_df()
    top_prod = compute_top_products(df, top_n=2)
    assert top_prod.iloc[0]["Description"] == "Prod B"
    assert top_prod.iloc[0]["Revenue"] == pytest.approx(180.0)

    countries = compute_country_performance(df)
    assert countries.iloc[0]["Country"] == "United Kingdom"
    assert countries.iloc[0]["Revenue"] == pytest.approx(180.0)

    weekday = compute_weekday_sales(df)
    assert not weekday.empty
    assert weekday["Revenue"].sum() == pytest.approx(330.0)


def test_repeat_customers_and_rfm_segmentation() -> None:
    df = _sample_clean_df()
    repeat = compute_repeat_customer_analysis(df)

    # C1 has 3 orders (20+30+80=130), C2 has 1 order (100), C3 has 1 order (50)
    assert repeat["total_identified_customers"] == 3
    assert repeat["repeat_customers"] == 1
    assert repeat["one_time_customers"] == 2
    assert repeat["repeat_rate_pct"] == pytest.approx(33.33, abs=0.01)

    rfm, segments = compute_rfm_segmentation(df)
    assert len(rfm) == 3
    assert not segments.empty
    assert set(["R_Score", "F_Score", "M_Score", "Segment"]).issubset(rfm.columns)
