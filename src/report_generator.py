"""Report generation and multi-format export utilities (CSV, Excel, Markdown, PDF) for RetailLens."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src.analytics import KPIStats
from src.config import APP_NAME, APP_SUBTITLE, REPORTS_DIR, ensure_directories


def _pdf_safe(text: Any) -> str:
    """Normalize text for built-in PDF Latin-1 fonts without raising encoding errors."""
    raw = str(text)
    replacements = {
        "—": "-",
        "–": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "…": "...",
    }
    for src_ch, dst_ch in replacements.items():
        raw = raw.replace(src_ch, dst_ch)
    return raw.encode("latin-1", errors="replace").decode("latin-1")


def export_cleaned_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize dataframe to UTF-8 CSV bytes."""
    return df.to_csv(index=False).encode("utf-8")


def _style_worksheet(ws: Any, header_fill_hex: str = "1E293B") -> None:
    """Apply clean header styling, freeze panes, and sensible column widths."""
    header_fill = PatternFill(start_color=header_fill_hex, end_color=header_fill_hex, fill_type="solid")
    header_font = Font(color="F8FAFC", bold=True, size=10)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")

    ws.freeze_panes = "A2"
    for col_idx, col_cells in enumerate(ws.iter_cols(min_row=1, max_row=min(ws.max_row, 200)), start=1):
        max_len = max((len(str(c.value or "")) for c in col_cells), default=10)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 4, 12), 42)


def _build_kpi_rows(kpis: KPIStats) -> list[dict[str, Any]]:
    """Build KPI rows using N/A for metrics whose source columns are absent."""
    return [
        {"Metric": "Total Revenue", "Value": kpis.total_revenue if kpis.has_revenue else "N/A"},
        {"Metric": "Total Orders", "Value": kpis.total_orders if kpis.has_orders else "N/A"},
        {"Metric": "Total Customers", "Value": kpis.total_customers if kpis.has_customers else "N/A"},
        {"Metric": "Total Products", "Value": kpis.total_products if kpis.has_products else "N/A"},
        {"Metric": "Average Order Value", "Value": kpis.average_order_value if kpis.has_orders else "N/A"},
        {"Metric": "Total Quantity Sold", "Value": kpis.total_quantity_sold if kpis.has_quantity else "N/A"},
        {"Metric": "Total Transactions", "Value": kpis.total_transactions},
    ]


def export_cleaned_excel_bytes(
    df: pd.DataFrame,
    kpis: KPIStats | None = None,
    max_data_rows: int = 1_000_000,
) -> bytes:
    """Export cleaned dataset and KPI summary to a formatted OpenPyXL Excel workbook."""
    buffer = io.BytesIO()
    export_df = df.head(max_data_rows).copy()

    # Convert timezone-aware datetimes if any before Excel serialization
    for col in export_df.select_dtypes(include=["datetimetz"]).columns:
        export_df[col] = export_df[col].dt.tz_localize(None)

    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        if kpis is not None:
            pd.DataFrame(_build_kpi_rows(kpis)).to_excel(writer, sheet_name="Executive_KPIs", index=False)
            _style_worksheet(writer.sheets["Executive_KPIs"])

        export_df.to_excel(writer, sheet_name="Cleaned_Transactions", index=False)
        _style_worksheet(writer.sheets["Cleaned_Transactions"])

    buffer.seek(0)
    return buffer.getvalue()


def export_analytical_summary_excel(
    kpis: KPIStats,
    monthly_df: pd.DataFrame,
    top_products_df: pd.DataFrame,
    country_df: pd.DataFrame,
    segment_df: pd.DataFrame | None = None,
) -> bytes:
    """Export a multi-sheet executive analytical summary workbook."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        kpi_df = pd.DataFrame(_build_kpi_rows(kpis))
        kpi_df.to_excel(writer, sheet_name="Executive_KPIs", index=False)
        _style_worksheet(writer.sheets["Executive_KPIs"])

        if not monthly_df.empty:
            monthly_df.to_excel(writer, sheet_name="Monthly_Trends", index=False)
            _style_worksheet(writer.sheets["Monthly_Trends"])

        if not top_products_df.empty:
            top_products_df.to_excel(writer, sheet_name="Top_Products", index=False)
            _style_worksheet(writer.sheets["Top_Products"])

        if not country_df.empty:
            country_df.to_excel(writer, sheet_name="Country_Breakdown", index=False)
            _style_worksheet(writer.sheets["Country_Breakdown"])

        if segment_df is not None and not segment_df.empty:
            segment_df.to_excel(writer, sheet_name="RFM_Segments", index=False)
            _style_worksheet(writer.sheets["RFM_Segments"])

    buffer.seek(0)
    return buffer.getvalue()


def export_analytical_summary_markdown(
    dataset_name: str,
    kpis: KPIStats,
    monthly_df: pd.DataFrame,
    top_products_df: pd.DataFrame,
    country_df: pd.DataFrame,
    repeat_stats: dict[str, Any] | None = None,
    cleaning_report: dict[str, Any] | None = None,
    currency_symbol: str = "£",
) -> str:
    """Generate a structured Markdown analytical summary report."""
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# {APP_NAME} Analytical Summary Report",
        f"**Dataset:** {dataset_name}  ",
        f"**Generated:** {generated_at}  ",
        "",
        "> Note: Metrics reflect gross transaction revenue (`Quantity * UnitPrice`). "
        "Profit and margin metrics are omitted because unit cost data is not present in the dataset.",
        "",
        "## 1. Executive KPIs",
        f"- **Total Revenue:** {currency_symbol}{kpis.total_revenue:,.2f}",
        f"- **Total Orders:** {f'{kpis.total_orders:,}' if kpis.has_orders else 'N/A (No Order ID)'}",
        f"- **Total Customers:** {f'{kpis.total_customers:,}' if kpis.has_customers else 'N/A (No Customer ID)'}",
        f"- **Total Products:** {f'{kpis.total_products:,}' if kpis.has_products else 'N/A (No Product Field)'}",
        f"- **Average Order Value:** {f'{currency_symbol}{kpis.average_order_value:,.2f}' if kpis.has_orders else 'N/A'}",
        f"- **Total Quantity Sold:** {f'{kpis.total_quantity_sold:,.0f}' if kpis.has_quantity else 'N/A (No Quantity Field)'}",
        "",
    ]

    if cleaning_report:
        lines.extend(
            [
                "## 2. Data Quality & Cleaning Summary",
                f"- **Raw Records:** {cleaning_report.get('raw_rows', 0):,}",
                f"- **Cleaned Records:** {cleaning_report.get('cleaned_rows', 0):,}",
                f"- **Removed Records:** {cleaning_report.get('rows_removed', 0):,}",
                f"- **Retention Rate:** {cleaning_report.get('retention_rate_pct', 0.0):.2f}%",
                "",
            ]
        )

    if repeat_stats and repeat_stats.get("orders_available") and repeat_stats.get("total_identified_customers", 0) > 0:
        lines.extend(
            [
                "## 3. Repeat Customer Overview",
                f"- **Identified Customers:** {repeat_stats['total_identified_customers']:,}",
                f"- **Repeat Customers (2+ Orders):** {repeat_stats['repeat_customers']:,} ({repeat_stats['repeat_rate_pct']:.2f}%)",
                f"- **Repeat Revenue Share:** {repeat_stats['repeat_revenue_share_pct']:.2f}%",
                "",
            ]
        )

    if not top_products_df.empty:
        has_qty = "Quantity" in top_products_df.columns
        lines.append("## 4. Top Products by Revenue")
        lines.append(f"| Product | Revenue | {'Units' if has_qty else 'Records'} | Share (%) |")
        lines.append("| --- | ---: | ---: | ---: |")
        for _, row in top_products_df.head(10).iterrows():
            vol = int(row["Quantity"]) if has_qty else int(row.get("Transactions", 0))
            lines.append(
                f"| {row['Description']} | {currency_symbol}{row['Revenue']:,.2f} | "
                f"{vol:,} | {row.get('RevenueSharePct', 0.0):.2f}% |"
            )
        lines.append("")

    if not country_df.empty:
        has_ord = "Orders" in country_df.columns
        lines.append("## 5. Top Countries by Revenue")
        lines.append(f"| Country | Revenue | {'Orders' if has_ord else 'Records'} | Share (%) |")
        lines.append("| --- | ---: | ---: | ---: |")
        for _, row in country_df.head(10).iterrows():
            cnt = int(row["Orders"]) if has_ord else int(row.get("Transactions", 0))
            lines.append(
                f"| {row['Country']} | {currency_symbol}{row['Revenue']:,.2f} | "
                f"{cnt:,} | {row.get('RevenueSharePct', 0.0):.2f}% |"
            )
        lines.append("")

    if not monthly_df.empty:
        has_ord = "Orders" in monthly_df.columns
        lines.append("## 6. Monthly Performance")
        lines.append(f"| Month | Revenue | {'Orders' if has_ord else 'Records'} | AOV | MoM Growth (%) |")
        lines.append("| --- | ---: | ---: | ---: | ---: |")
        for _, row in monthly_df.iterrows():
            mom = row.get("MoM_Growth_Pct")
            mom_str = f"{mom:+.2f}%" if pd.notna(mom) else "N/A"
            cnt = int(row["Orders"]) if has_ord else int(row.get("Transactions", 0))
            aov_str = f"{currency_symbol}{row['AOV']:,.2f}" if "AOV" in monthly_df.columns else "N/A"
            lines.append(
                f"| {row['Month']} | {currency_symbol}{row['Revenue']:,.2f} | "
                f"{cnt:,} | {aov_str} | {mom_str} |"
            )
        lines.append("")

    return "\n".join(lines)


class _RetailPDF(FPDF):
    """Custom PDF layout for RetailLens executive BI reports."""

    def header(self) -> None:
        self.set_fill_color(15, 23, 42)
        self.rect(0, 0, 210, 24, "F")
        self.set_xy(12, 6)
        self.set_font("Helvetica", "B", 15)
        self.set_text_color(248, 250, 252)
        self.cell(100, 7, _pdf_safe(APP_NAME))
        self.set_xy(12, 13)
        self.set_font("Helvetica", "", 9)
        self.set_text_color(148, 163, 184)
        self.cell(120, 5, _pdf_safe(APP_SUBTITLE))
        self.set_y(28)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 8, _pdf_safe(f"{APP_NAME} Executive Report | Page {self.page_no()}"), align="C")


def export_pdf_report_bytes(
    dataset_name: str,
    kpis: KPIStats,
    monthly_df: pd.DataFrame,
    top_products_df: pd.DataFrame,
    country_df: pd.DataFrame,
    repeat_stats: dict[str, Any] | None = None,
    segment_df: pd.DataFrame | None = None,
    cleaning_report: dict[str, Any] | None = None,
    currency_symbol: str = "£",
) -> bytes:
    """Generate a formatted executive PDF report using fpdf2."""
    pdf = _RetailPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    # Title block
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(
        0,
        8,
        _pdf_safe(f"Executive Intelligence Report: {dataset_name}"),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(71, 85, 105)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    pdf.cell(
        0,
        5,
        _pdf_safe(f"Generated: {generated_at} | Gross revenue analysis (cost data not included)"),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.ln(3)

    def _section_title(title: str) -> None:
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(30, 41, 59)
        pdf.set_fill_color(241, 245, 249)
        pdf.cell(0, 7, _pdf_safe(f"  {title}"), fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(2)

    # 1. KPI Summary Grid
    _section_title("1. Key Performance Indicators")
    kpi_pairs = [
        ("Total Revenue", f"{currency_symbol}{kpis.total_revenue:,.2f}"),
        ("Total Orders", f"{kpis.total_orders:,}" if kpis.has_orders else "N/A"),
        ("Total Customers", f"{kpis.total_customers:,}" if kpis.has_customers else "N/A"),
        ("Total Products", f"{kpis.total_products:,}" if kpis.has_products else "N/A"),
        ("Average Order Value", f"{currency_symbol}{kpis.average_order_value:,.2f}" if kpis.has_orders else "N/A"),
        ("Total Quantity Sold", f"{kpis.total_quantity_sold:,.0f}" if kpis.has_quantity else "N/A"),
    ]
    pdf.set_font("Helvetica", "", 9.5)
    for idx in range(0, len(kpi_pairs), 2):
        left_k, left_v = kpi_pairs[idx]
        right_k, right_v = kpi_pairs[idx + 1]
        pdf.set_text_color(71, 85, 105)
        pdf.cell(42, 6, _pdf_safe(f"{left_k}:"), border=0)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(50, 6, _pdf_safe(left_v), border=0)

        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(42, 6, _pdf_safe(f"{right_k}:"), border=0)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(50, 6, _pdf_safe(right_v), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 9.5)
    pdf.ln(3)

    # 2. Data Cleaning Audit
    if cleaning_report:
        _section_title("2. Data Cleaning Audit")
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(30, 41, 59)
        audit_text = (
            f"Raw Rows: {cleaning_report.get('raw_rows', 0):,}  |  "
            f"Cleaned Rows: {cleaning_report.get('cleaned_rows', 0):,}  |  "
            f"Removed: {cleaning_report.get('rows_removed', 0):,}  |  "
            f"Retention: {cleaning_report.get('retention_rate_pct', 0.0):.2f}%"
        )
        pdf.cell(0, 6, _pdf_safe(audit_text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(2)

    # 3. Top Products Table
    if not top_products_df.empty:
        has_qty = "Quantity" in top_products_df.columns
        _section_title("3. Top Performing Products")
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(102, 6, "Product Description", border="B")
        pdf.cell(32, 6, "Revenue", border="B", align="R")
        pdf.cell(26, 6, "Units" if has_qty else "Records", border="B", align="R")
        pdf.cell(26, 6, "Share %", border="B", align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_font("Helvetica", "", 8.5)
        for _, row in top_products_df.head(8).iterrows():
            desc = str(row["Description"])[:48]
            vol = int(row["Quantity"]) if has_qty else int(row.get("Transactions", 0))
            pdf.cell(102, 5.5, _pdf_safe(desc))
            pdf.cell(32, 5.5, _pdf_safe(f"{currency_symbol}{row['Revenue']:,.2f}"), align="R")
            pdf.cell(26, 5.5, _pdf_safe(f"{vol:,}"), align="R")
            pdf.cell(
                26,
                5.5,
                _pdf_safe(f"{row.get('RevenueSharePct', 0.0):.2f}%"),
                align="R",
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )
        pdf.ln(3)

    # 4. Top Countries Table
    if not country_df.empty:
        has_ord = "Orders" in country_df.columns
        _section_title("4. Geographic Revenue Breakdown")
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(82, 6, "Country", border="B")
        pdf.cell(38, 6, "Revenue", border="B", align="R")
        pdf.cell(32, 6, "Orders" if has_ord else "Records", border="B", align="R")
        pdf.cell(34, 6, "Share %", border="B", align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_font("Helvetica", "", 8.5)
        for _, row in country_df.head(8).iterrows():
            cnt = int(row["Orders"]) if has_ord else int(row.get("Transactions", 0))
            pdf.cell(82, 5.5, _pdf_safe(str(row["Country"])[:36]))
            pdf.cell(38, 5.5, _pdf_safe(f"{currency_symbol}{row['Revenue']:,.2f}"), align="R")
            pdf.cell(32, 5.5, _pdf_safe(f"{cnt:,}"), align="R")
            pdf.cell(
                34,
                5.5,
                _pdf_safe(f"{row.get('RevenueSharePct', 0.0):.2f}%"),
                align="R",
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )
        pdf.ln(3)

    # 5. Customer Retention & RFM Highlights
    if (repeat_stats and repeat_stats.get("orders_available") and repeat_stats.get("total_identified_customers", 0) > 0) or (
        segment_df is not None and not segment_df.empty
    ):
        _section_title("5. Customer & RFM Highlights")
        pdf.set_font("Helvetica", "", 9)
        if repeat_stats and repeat_stats.get("orders_available") and repeat_stats.get("total_identified_customers", 0) > 0:
            pdf.cell(
                0,
                6,
                _pdf_safe(
                    f"Identified Customers: {repeat_stats['total_identified_customers']:,} | "
                    f"Repeat Rate: {repeat_stats['repeat_rate_pct']:.2f}% | "
                    f"Repeat Revenue Share: {repeat_stats['repeat_revenue_share_pct']:.2f}%"
                ),
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )
        if segment_df is not None and not segment_df.empty:
            pdf.ln(1)
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.cell(62, 6, "RFM Segment", border="B")
            pdf.cell(36, 6, "Customers", border="B", align="R")
            pdf.cell(44, 6, "Total Revenue", border="B", align="R")
            pdf.cell(44, 6, "Avg Monetary", border="B", align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.set_font("Helvetica", "", 8.5)
            for _, row in segment_df.head(6).iterrows():
                pdf.cell(62, 5.5, _pdf_safe(row["Segment"]))
                pdf.cell(36, 5.5, _pdf_safe(f"{int(row['Customers']):,}"), align="R")
                pdf.cell(44, 5.5, _pdf_safe(f"{currency_symbol}{row['TotalRevenue']:,.2f}"), align="R")
                pdf.cell(
                    44,
                    5.5,
                    _pdf_safe(f"{currency_symbol}{row['AvgMonetary']:,.2f}"),
                    align="R",
                    new_x=XPos.LMARGIN,
                    new_y=YPos.NEXT,
                )

    # 6. Monthly Sales Trend (Compact)
    if not monthly_df.empty:
        has_ord = "Orders" in monthly_df.columns
        has_aov = "AOV" in monthly_df.columns
        pdf.ln(3)
        _section_title("6. Monthly Revenue & MoM Growth")
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(40, 6, "Month", border="B")
        pdf.cell(48, 6, "Revenue", border="B", align="R")
        pdf.cell(34, 6, "Orders" if has_ord else "Records", border="B", align="R")
        pdf.cell(34, 6, "AOV", border="B", align="R")
        pdf.cell(30, 6, "MoM %", border="B", align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_font("Helvetica", "", 8.5)
        for _, row in monthly_df.tail(13).iterrows():
            mom = row.get("MoM_Growth_Pct")
            mom_str = f"{mom:+.2f}%" if pd.notna(mom) else "-"
            cnt = int(row["Orders"]) if has_ord else int(row.get("Transactions", 0))
            aov_str = f"{currency_symbol}{row['AOV']:,.2f}" if has_aov else "N/A"
            pdf.cell(40, 5.5, _pdf_safe(row["Month"]))
            pdf.cell(48, 5.5, _pdf_safe(f"{currency_symbol}{row['Revenue']:,.2f}"), align="R")
            pdf.cell(34, 5.5, _pdf_safe(f"{cnt:,}"), align="R")
            pdf.cell(34, 5.5, _pdf_safe(aov_str), align="R")
            pdf.cell(30, 5.5, _pdf_safe(mom_str), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    raw_output = pdf.output()
    return bytes(raw_output)


def save_report_to_disk(data: bytes | str, filename: str) -> Path:
    """Save an exported report file to the ``reports/`` directory."""
    ensure_directories()
    safe_name = Path(filename).name
    target = REPORTS_DIR / safe_name
    if isinstance(data, str):
        target.write_text(data, encoding="utf-8")
    else:
        target.write_bytes(data)
    return target
