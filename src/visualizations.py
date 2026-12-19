"""Interactive Plotly visualizations styled for the RetailLens dark SaaS interface."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.config import CHART_COLOR_SEQUENCE, THEME_COLORS


def _apply_saas_layout(
    fig: go.Figure,
    title: str = "",
    height: int = 380,
    show_legend: bool = False,
) -> go.Figure:
    """Apply consistent commercial dark-mode styling to a Plotly figure."""
    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=15, color=THEME_COLORS["text_primary"], family="Inter, Segoe UI, sans-serif"),
            x=0.01,
            xanchor="left",
        )
        if title
        else None,
        height=height,
        margin=dict(l=16, r=16, t=48 if title else 24, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=THEME_COLORS["text_secondary"], family="Inter, Segoe UI, sans-serif", size=12),
        showlegend=show_legend,
        legend=dict(
            bgcolor="rgba(19, 27, 41, 0.7)",
            bordercolor=THEME_COLORS["border"],
            borderwidth=1,
            font=dict(color=THEME_COLORS["text_secondary"], size=11),
        ),
        hoverlabel=dict(
            bgcolor="#0F172A",
            bordercolor=THEME_COLORS["accent_primary"],
            font=dict(color="#F8FAFC", size=12),
        ),
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor=THEME_COLORS["border"],
        tickfont=dict(color=THEME_COLORS["text_secondary"], size=11),
        title_font=dict(color=THEME_COLORS["text_secondary"], size=12),
    )
    fig.update_yaxes(
        gridcolor="rgba(38, 50, 68, 0.65)",
        zerolinecolor=THEME_COLORS["border"],
        tickfont=dict(color=THEME_COLORS["text_secondary"], size=11),
        title_font=dict(color=THEME_COLORS["text_secondary"], size=12),
    )
    return fig


def _truncate_label(text: str, max_len: int = 34) -> str:
    text_str = str(text)
    return text_str if len(text_str) <= max_len else f"{text_str[: max_len - 3]}..."


def plot_revenue_over_time(time_df: pd.DataFrame, currency_symbol: str = "£") -> go.Figure:
    """Plot interactive area chart for revenue over time."""
    fig = go.Figure()
    if time_df.empty:
        return _apply_saas_layout(fig, "Revenue Over Time")

    has_orders = "Orders" in time_df.columns and "AOV" in time_df.columns
    if has_orders:
        customdata = time_df[["Orders", "AOV"]].to_numpy()
        hover = (
            "<b>%{x|%Y-%m-%d}</b><br>"
            f"Revenue: {currency_symbol}%{{y:,.2f}}<br>"
            "Orders: %{customdata[0]:,}<br>"
            f"AOV: {currency_symbol}%{{customdata[1]:,.2f}}<extra></extra>"
        )
    else:
        customdata = time_df[["Transactions"]].to_numpy() if "Transactions" in time_df.columns else None
        hover = (
            "<b>%{x|%Y-%m-%d}</b><br>"
            f"Revenue: {currency_symbol}%{{y:,.2f}}<br>"
            + ("Records: %{customdata[0]:,}<extra></extra>" if customdata is not None else "<extra></extra>")
        )

    fig.add_trace(
        go.Scatter(
            x=time_df["Period"],
            y=time_df["Revenue"],
            mode="lines",
            name="Revenue",
            line=dict(color=THEME_COLORS["accent_primary"], width=2.4),
            fill="tozeroy",
            fillcolor="rgba(56, 189, 248, 0.14)",
            customdata=customdata,
            hovertemplate=hover,
        )
    )
    fig.update_yaxes(title_text=f"Revenue ({currency_symbol})")
    return _apply_saas_layout(fig, "Revenue Trajectory Over Time", height=380)


def plot_monthly_trends(monthly_df: pd.DataFrame, currency_symbol: str = "£") -> go.Figure:
    """Plot monthly revenue bars alongside order volume (when available) or transaction count."""
    has_orders = not monthly_df.empty and "Orders" in monthly_df.columns
    fig = make_subplots(specs=[[{"secondary_y": has_orders}]])
    if monthly_df.empty:
        return _apply_saas_layout(fig, "Monthly Sales Trends")

    fig.add_trace(
        go.Bar(
            x=monthly_df["Month"],
            y=monthly_df["Revenue"],
            name="Monthly Revenue",
            marker=dict(color=THEME_COLORS["accent_primary"], cornerradius=4),
            hovertemplate=f"<b>%{{x}}</b><br>Revenue: {currency_symbol}%{{y:,.2f}}<extra></extra>",
        ),
        secondary_y=False if has_orders else None,
    )
    if has_orders:
        fig.add_trace(
            go.Scatter(
                x=monthly_df["Month"],
                y=monthly_df["Orders"],
                name="Total Orders",
                mode="lines+markers",
                line=dict(color=THEME_COLORS["success"], width=2.4),
                marker=dict(size=6, color=THEME_COLORS["success"]),
                hovertemplate="<b>%{x}</b><br>Orders: %{y:,}<extra></extra>",
            ),
            secondary_y=True,
        )
        fig.update_yaxes(title_text=f"Revenue ({currency_symbol})", secondary_y=False)
        fig.update_yaxes(title_text="Orders", secondary_y=True, showgrid=False)
        return _apply_saas_layout(fig, "Monthly Revenue & Order Volume", height=380, show_legend=True)

    fig.update_yaxes(title_text=f"Revenue ({currency_symbol})")
    return _apply_saas_layout(fig, "Monthly Gross Revenue", height=380, show_legend=False)


def plot_mom_growth(monthly_df: pd.DataFrame) -> go.Figure:
    """Plot Month-over-Month revenue growth percentage."""
    fig = go.Figure()
    if monthly_df.empty or "MoM_Growth_Pct" not in monthly_df.columns:
        return _apply_saas_layout(fig, "Month-over-Month Revenue Growth (%)")

    valid = monthly_df.dropna(subset=["MoM_Growth_Pct"])
    if valid.empty:
        return _apply_saas_layout(fig, "Month-over-Month Revenue Growth (%)")

    colors = [
        THEME_COLORS["success"] if val >= 0 else THEME_COLORS["danger"]
        for val in valid["MoM_Growth_Pct"]
    ]
    fig.add_trace(
        go.Bar(
            x=valid["Month"],
            y=valid["MoM_Growth_Pct"],
            marker=dict(color=colors, cornerradius=4),
            hovertemplate="<b>%{x}</b><br>MoM Growth: %{y:+.2f}%<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_dash="dot", line_color=THEME_COLORS["text_muted"])
    fig.update_yaxes(title_text="Growth (%)")
    return _apply_saas_layout(fig, "Month-over-Month Revenue Growth (%)", height=360)


def plot_top_products(
    products_df: pd.DataFrame,
    metric: str = "Revenue",
    currency_symbol: str = "£",
) -> go.Figure:
    """Plot horizontal bar chart of top performing products."""
    fig = go.Figure()
    if products_df.empty:
        return _apply_saas_layout(fig, "Top 10 Products")

    resolved_metric = metric if metric in products_df.columns else "Revenue"
    ordered = products_df.sort_values(resolved_metric, ascending=True).copy()
    ordered["ShortDesc"] = ordered["Description"].map(lambda x: _truncate_label(x, 34))

    extra_col = "Quantity" if (resolved_metric == "Revenue" and "Quantity" in ordered.columns) else (
        "Revenue" if resolved_metric == "Quantity" else "Transactions"
    )
    extra_label = "Units" if extra_col == "Quantity" else ("Revenue" if extra_col == "Revenue" else "Records")

    if resolved_metric == "Revenue" and extra_col == "Quantity":
        hover_fmt = (
            f"<b>%{{customdata[0]}}</b><br>Revenue: {currency_symbol}%{{x:,.2f}}<br>Units: %{{customdata[1]:,}}<extra></extra>"
        )
    elif resolved_metric == "Revenue":
        hover_fmt = (
            f"<b>%{{customdata[0]}}</b><br>Revenue: {currency_symbol}%{{x:,.2f}}<br>{extra_label}: %{{customdata[1]:,}}<extra></extra>"
        )
    else:
        hover_fmt = (
            f"<b>%{{customdata[0]}}</b><br>Units Sold: %{{x:,}}<br>Revenue: {currency_symbol}%{{customdata[1]:,.2f}}<extra></extra>"
        )

    fig.add_trace(
        go.Bar(
            x=ordered[resolved_metric],
            y=ordered["ShortDesc"],
            orientation="h",
            marker=dict(
                color=ordered[resolved_metric],
                colorscale=[[0, "#1D4ED8"], [0.5, "#38BDF8"], [1, "#34D399"]],
                cornerradius=4,
            ),
            customdata=ordered[["Description", extra_col]].to_numpy(),
            hovertemplate=hover_fmt,
        )
    )
    fig.update_xaxes(
        title_text=f"Revenue ({currency_symbol})" if resolved_metric == "Revenue" else "Units Sold"
    )
    return _apply_saas_layout(fig, f"Top {len(ordered)} Products by {resolved_metric}", height=400)


def plot_product_performance_scatter(
    products_df: pd.DataFrame,
    currency_symbol: str = "£",
) -> go.Figure:
    """Plot product performance matrix using available metrics (Orders/Transactions vs Revenue)."""
    if products_df.empty:
        return _apply_saas_layout(go.Figure(), "Product Performance Matrix")

    x_col = "Orders" if "Orders" in products_df.columns else "Transactions"
    x_label = "Distinct Orders" if x_col == "Orders" else "Transaction Line Items"
    size_col = "Quantity" if "Quantity" in products_df.columns else None
    color_col = "AvgUnitPrice" if "AvgUnitPrice" in products_df.columns else "RevenueSharePct"

    fig = px.scatter(
        products_df,
        x=x_col,
        y="Revenue",
        size=size_col,
        color=color_col if color_col in products_df.columns else None,
        hover_name="Description",
        color_continuous_scale="Tealgrn",
        size_max=42,
    )
    fig.update_traces(
        hovertemplate=(
            "<b>%{hovertext}</b><br>"
            f"{x_label}: %{{x:,}}<br>"
            f"Revenue: {currency_symbol}%{{y:,.2f}}<extra></extra>"
        )
    )
    fig.update_xaxes(title_text=x_label)
    fig.update_yaxes(title_text=f"Revenue ({currency_symbol})")
    return _apply_saas_layout(fig, f"Best-Performing Products ({x_label} vs. Revenue)", height=400)


def plot_top_countries(country_df: pd.DataFrame, currency_symbol: str = "£") -> go.Figure:
    """Plot top countries ranked by revenue."""
    fig = go.Figure()
    if country_df.empty:
        return _apply_saas_layout(fig, "Top 10 Countries")

    ordered = country_df.head(10).sort_values("Revenue", ascending=True)
    count_col = "Orders" if "Orders" in ordered.columns else "Transactions"
    count_label = "Orders" if count_col == "Orders" else "Records"

    fig.add_trace(
        go.Bar(
            x=ordered["Revenue"],
            y=ordered["Country"],
            orientation="h",
            marker=dict(color=THEME_COLORS["accent_secondary"], cornerradius=4),
            customdata=ordered[[count_col, "RevenueSharePct"]].to_numpy(),
            hovertemplate=(
                "<b>%{y}</b><br>"
                f"Revenue: {currency_symbol}%{{x:,.2f}} (%{{customdata[1]:.2f}}%)<br>"
                f"{count_label}: %{{customdata[0]:,}}<extra></extra>"
            ),
        )
    )
    fig.update_xaxes(title_text=f"Revenue ({currency_symbol})")
    return _apply_saas_layout(fig, "Top 10 Countries by Revenue", height=400)


def plot_country_distribution(country_df: pd.DataFrame, currency_symbol: str = "£") -> go.Figure:
    """Plot donut distribution of revenue across top countries plus Rest of World."""
    if country_df.empty:
        return _apply_saas_layout(go.Figure(), "Revenue Distribution by Country")

    top_n = 6
    if len(country_df) > top_n:
        top = country_df.head(top_n)[["Country", "Revenue"]].copy()
        other_rev = float(country_df.iloc[top_n:]["Revenue"].sum())
        if other_rev > 0:
            top = pd.concat(
                [top, pd.DataFrame([{"Country": "Other Markets", "Revenue": round(other_rev, 2)}])],
                ignore_index=True,
            )
    else:
        top = country_df[["Country", "Revenue"]].copy()

    fig = px.pie(
        top,
        values="Revenue",
        names="Country",
        hole=0.56,
        color_discrete_sequence=CHART_COLOR_SEQUENCE,
    )
    fig.update_traces(
        textposition="inside",
        textinfo="percent",
        hovertemplate=f"<b>%{{label}}</b><br>Revenue: {currency_symbol}%{{value:,.2f}} (%{{percent}})<extra></extra>",
    )
    return _apply_saas_layout(fig, "Revenue Distribution by Country", height=400, show_legend=True)


def plot_weekday_sales(weekday_df: pd.DataFrame, currency_symbol: str = "£") -> go.Figure:
    """Plot sales revenue across days of the week."""
    fig = go.Figure()
    if weekday_df.empty:
        return _apply_saas_layout(fig, "Sales by Weekday")

    has_orders = "Orders" in weekday_df.columns and "AOV" in weekday_df.columns
    if has_orders:
        customdata = weekday_df[["Orders", "AOV"]].to_numpy()
        hover = (
            "<b>%{x}</b><br>"
            f"Revenue: {currency_symbol}%{{y:,.2f}}<br>"
            "Orders: %{customdata[0]:,}<br>"
            f"AOV: {currency_symbol}%{{customdata[1]:,.2f}}<extra></extra>"
        )
    else:
        customdata = weekday_df[["Transactions"]].to_numpy() if "Transactions" in weekday_df.columns else None
        hover = (
            "<b>%{x}</b><br>"
            f"Revenue: {currency_symbol}%{{y:,.2f}}<br>"
            + ("Records: %{customdata[0]:,}<extra></extra>" if customdata is not None else "<extra></extra>")
        )

    fig.add_trace(
        go.Bar(
            x=weekday_df["Weekday"],
            y=weekday_df["Revenue"],
            marker=dict(color=THEME_COLORS["accent_primary"], cornerradius=5),
            customdata=customdata,
            hovertemplate=hover,
        )
    )
    fig.update_yaxes(title_text=f"Revenue ({currency_symbol})")
    return _apply_saas_layout(fig, "Sales Performance by Weekday", height=360)


def plot_hourly_sales(hourly_df: pd.DataFrame, currency_symbol: str = "£") -> go.Figure:
    """Plot order and revenue cadence by hour of day."""
    fig = go.Figure()
    if hourly_df.empty:
        return _apply_saas_layout(fig, "Hourly Sales Activity")

    count_col = "Orders" if "Orders" in hourly_df.columns else "Transactions"
    count_label = "Orders" if count_col == "Orders" else "Records"

    fig.add_trace(
        go.Scatter(
            x=hourly_df["Hour"],
            y=hourly_df["Revenue"],
            mode="lines+markers",
            line=dict(color="#10B981", width=2.4),
            fill="tozeroy",
            fillcolor="rgba(16, 185, 129, 0.14)",
            customdata=hourly_df[count_col] if count_col in hourly_df.columns else None,
            hovertemplate=(
                "<b>%{x:02d}:00</b><br>"
                f"Revenue: {currency_symbol}%{{y:,.2f}}<br>"
                + (f"{count_label}: %{{customdata:,}}<extra></extra>" if count_col in hourly_df.columns else "<extra></extra>")
            ),
        )
    )
    fig.update_xaxes(title_text="Hour of Day (24h)", dtick=2)
    fig.update_yaxes(title_text=f"Revenue ({currency_symbol})")
    return _apply_saas_layout(fig, "Intraday Revenue Cadence", height=360)


def plot_customer_purchasing_analysis(
    customer_df: pd.DataFrame,
    currency_symbol: str = "£",
) -> go.Figure:
    """Plot top customers by spend alongside order or transaction count."""
    fig = go.Figure()
    if customer_df.empty:
        return _apply_saas_layout(fig, "Customer Purchasing Analysis")

    top_cust = customer_df.head(15).sort_values("TotalSpend", ascending=True)
    has_orders = "Orders" in top_cust.columns and "AvgOrderValue" in top_cust.columns
    if has_orders:
        customdata = top_cust[["Orders", "AvgOrderValue"]].to_numpy()
        hover = (
            "<b>Customer %{y}</b><br>"
            f"Total Spend: {currency_symbol}%{{x:,.2f}}<br>"
            "Orders: %{customdata[0]:,}<br>"
            f"AOV: {currency_symbol}%{{customdata[1]:,.2f}}<extra></extra>"
        )
    else:
        customdata = top_cust[["Transactions"]].to_numpy() if "Transactions" in top_cust.columns else None
        hover = (
            "<b>Customer %{y}</b><br>"
            f"Total Spend: {currency_symbol}%{{x:,.2f}}<br>"
            + ("Records: %{customdata[0]:,}<extra></extra>" if customdata is not None else "<extra></extra>")
        )

    fig.add_trace(
        go.Bar(
            x=top_cust["TotalSpend"],
            y=top_cust["CustomerID"].astype(str),
            orientation="h",
            marker=dict(color="#10B981", cornerradius=4),
            customdata=customdata,
            hovertemplate=hover,
        )
    )
    fig.update_xaxes(title_text=f"Total Spend ({currency_symbol})")
    fig.update_yaxes(title_text="Customer ID")
    return _apply_saas_layout(fig, "Top 15 Customers by Spend", height=400)


def plot_rfm_segments(segment_df: pd.DataFrame, currency_symbol: str = "£") -> go.Figure:
    """Plot customer count vs. revenue share across RFM segments."""
    if segment_df.empty:
        return _apply_saas_layout(go.Figure(), "RFM Customer Segments")

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Bar(
            x=segment_df["Segment"],
            y=segment_df["TotalRevenue"],
            name="Segment Revenue",
            marker=dict(color=THEME_COLORS["accent_primary"], cornerradius=4),
            hovertemplate=f"<b>%{{x}}</b><br>Revenue: {currency_symbol}%{{y:,.2f}}<extra></extra>",
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=segment_df["Segment"],
            y=segment_df["Customers"],
            name="Customer Count",
            mode="lines+markers",
            line=dict(color=THEME_COLORS["warning"], width=2.4),
            marker=dict(size=7),
            hovertemplate="<b>%{x}</b><br>Customers: %{y:,}<extra></extra>",
        ),
        secondary_y=True,
    )
    fig.update_yaxes(title_text=f"Revenue ({currency_symbol})", secondary_y=False)
    fig.update_yaxes(title_text="Customers", secondary_y=True, showgrid=False)
    return _apply_saas_layout(fig, "RFM Segment Revenue vs. Customer Volume", height=400, show_legend=True)


def plot_rfm_scatter(rfm_df: pd.DataFrame, currency_symbol: str = "£") -> go.Figure:
    """Plot Recency vs. Frequency colored by RFM segment (capped sample for rendering speed)."""
    if rfm_df.empty:
        return _apply_saas_layout(go.Figure(), "RFM Customer Map")

    plot_df = rfm_df.head(2000)
    fig = px.scatter(
        plot_df,
        x="Recency",
        y="Frequency",
        color="Segment",
        size="Monetary",
        size_max=28,
        color_discrete_sequence=CHART_COLOR_SEQUENCE,
        hover_name="CustomerID",
    )
    fig.update_traces(
        hovertemplate=(
            "<b>Customer %{hovertext}</b><br>"
            "Recency: %{x} days<br>"
            "Frequency: %{y} orders<extra></extra>"
        )
    )
    fig.update_xaxes(title_text="Recency (Days Since Last Purchase)")
    fig.update_yaxes(title_text="Purchase Frequency (Orders)")
    return _apply_saas_layout(fig, "RFM Distribution (Recency vs. Frequency)", height=410, show_legend=True)


def plot_repeat_vs_onetime(breakdown_df: pd.DataFrame, currency_symbol: str = "£") -> go.Figure:
    """Plot donut chart comparing repeat vs. one-time customer revenue contribution."""
    if breakdown_df.empty:
        return _apply_saas_layout(go.Figure(), "Repeat vs. One-Time Revenue Share")

    fig = px.pie(
        breakdown_df,
        values="TotalRevenue",
        names="BuyerType",
        hole=0.58,
        color_discrete_sequence=[THEME_COLORS["success"], THEME_COLORS["accent_secondary"]],
    )
    fig.update_traces(
        textinfo="percent+label",
        hovertemplate=f"<b>%{{label}}</b><br>Revenue: {currency_symbol}%{{value:,.2f}} (%{{percent}})<extra></extra>",
    )
    return _apply_saas_layout(fig, "Revenue Share: Repeat vs. One-Time Buyers", height=360, show_legend=True)
