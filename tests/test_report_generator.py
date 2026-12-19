"""Tests for CSV, Excel, Markdown, and PDF report exports."""

from __future__ import annotations

import io

import openpyxl
import pandas as pd

from src.analytics import (
    compute_country_performance,
    compute_kpis,
    compute_monthly_trends,
    compute_repeat_customer_analysis,
    compute_rfm_segmentation,
    compute_top_products,
)
from src.report_generator import (
    export_analytical_summary_excel,
    export_analytical_summary_markdown,
    export_cleaned_csv_bytes,
    export_cleaned_excel_bytes,
    export_pdf_report_bytes,
)


def _sample_export_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "InvoiceNo": ["100", "101"],
            "StockCode": ["A1", "A2"],
            "Description": ["Ceramic Vase — Edition", "Glass Lantern ★"],
            "Quantity": [3, 2],
            "InvoiceDate": pd.to_datetime(["2025-01-10", "2025-02-12"]),
            "UnitPrice": [25.0, 40.0],
            "CustomerID": ["C1", "C1"],
            "Country": ["United Kingdom", "United Kingdom"],
            "Revenue": [75.0, 80.0],
        }
    )


def test_csv_and_excel_exports() -> None:
    df = _sample_export_df()
    kpis = compute_kpis(df)

    csv_bytes = export_cleaned_csv_bytes(df)
    assert b"Ceramic Vase" in csv_bytes

    xlsx_bytes = export_cleaned_excel_bytes(df, kpis=kpis)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert "Executive_KPIs" in wb.sheetnames
    assert "Cleaned_Transactions" in wb.sheetnames


def test_analytical_summary_and_pdf_export() -> None:
    df = _sample_export_df()
    kpis = compute_kpis(df)
    monthly = compute_monthly_trends(df)
    top_prod = compute_top_products(df)
    country = compute_country_performance(df)
    repeat = compute_repeat_customer_analysis(df)
    _, segments = compute_rfm_segmentation(df)

    summary_xlsx = export_analytical_summary_excel(kpis, monthly, top_prod, country, segments)
    wb = openpyxl.load_workbook(io.BytesIO(summary_xlsx))
    assert set(["Executive_KPIs", "Monthly_Trends", "Top_Products", "Country_Breakdown", "RFM_Segments"]).issubset(
        wb.sheetnames
    )

    md = export_analytical_summary_markdown("Test Set", kpis, monthly, top_prod, country, repeat)
    assert "# RetailLens Analytical Summary Report" in md

    pdf_bytes = export_pdf_report_bytes(
        "Test Set",
        kpis,
        monthly,
        top_prod,
        country,
        repeat_stats=repeat,
        segment_df=segments,
        cleaning_report={"raw_rows": 4, "cleaned_rows": 2, "rows_removed": 2, "retention_rate_pct": 50.0},
    )
    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 1000
