"""Business intelligence calculations, capability detection, time-series trends, and RFM analytics."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

GUEST_CUSTOMER_LABELS = {"Guest / Unregistered", "Unknown", "None", "nan", ""}


@dataclass
class DatasetCapabilities:
    """Boolean capability flags reflecting which analytical dimensions exist in a dataset."""

    has_revenue: bool = False
    has_quantity: bool = False
    has_unit_price: bool = False
    has_orders: bool = False
    has_customers: bool = False
    has_products: bool = False
    has_countries: bool = False
    has_dates: bool = False

    def to_dict(self) -> dict[str, bool]:
        return asdict(self)


@dataclass
class KPIStats:
    """Core retail executive KPIs paired with supporting capability flags."""

    total_revenue: float
    total_orders: int
    total_customers: int
    total_products: int
    average_order_value: float
    total_quantity_sold: float
    total_transactions: int
    has_revenue: bool = True
    has_orders: bool = False
    has_customers: bool = False
    has_products: bool = False
    has_quantity: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def ensure_revenue_column(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure ``Revenue`` exists on the dataframe without mutating the caller's frame."""
    if df is None or df.empty:
        return pd.DataFrame()
    out = df.copy()
    if "Revenue" not in out.columns and {"Quantity", "UnitPrice"}.issubset(out.columns):
        qty = pd.to_numeric(out["Quantity"], errors="coerce").fillna(0.0)
        price = pd.to_numeric(out["UnitPrice"], errors="coerce").fillna(0.0)
        out["Revenue"] = (qty * price).round(4)
    return out


def _valid_customer_mask(df: pd.DataFrame) -> pd.Series:
    """Return boolean mask for rows belonging to identified customers."""
    if "CustomerID" not in df.columns:
        return pd.Series(False, index=df.index)
    cust = df["CustomerID"].astype(str).str.strip()
    return df["CustomerID"].notna() & (~cust.isin(GUEST_CUSTOMER_LABELS))


def get_dataset_capabilities(df: pd.DataFrame) -> DatasetCapabilities:
    """Inspect a dataframe and report which analytical dimensions are genuinely supported."""
    if df is None or df.empty:
        return DatasetCapabilities()

    has_revenue = (
        ("Revenue" in df.columns and pd.to_numeric(df["Revenue"], errors="coerce").notna().any())
        or ({"Quantity", "UnitPrice"}.issubset(df.columns))
    )
    has_quantity = "Quantity" in df.columns and bool(pd.to_numeric(df["Quantity"], errors="coerce").notna().any())
    has_unit_price = "UnitPrice" in df.columns and bool(pd.to_numeric(df["UnitPrice"], errors="coerce").notna().any())
    has_orders = "InvoiceNo" in df.columns and bool(df["InvoiceNo"].dropna().astype(str).str.strip().ne("").any())
    has_customers = "CustomerID" in df.columns and bool(_valid_customer_mask(df).any())
    has_products = (
        ("Description" in df.columns and bool(df["Description"].dropna().astype(str).str.strip().ne("").any()))
        or ("StockCode" in df.columns and bool(df["StockCode"].dropna().astype(str).str.strip().ne("").any()))
    )
    has_countries = "Country" in df.columns and bool(df["Country"].dropna().astype(str).str.strip().ne("").any())
    has_dates = False
    if "InvoiceDate" in df.columns:
        has_dates = bool(pd.to_datetime(df["InvoiceDate"], errors="coerce").notna().any())

    return DatasetCapabilities(
        has_revenue=bool(has_revenue),
        has_quantity=has_quantity,
        has_unit_price=has_unit_price,
        has_orders=has_orders,
        has_customers=has_customers,
        has_products=has_products,
        has_countries=has_countries,
        has_dates=has_dates,
    )


def apply_filters(
    df: pd.DataFrame,
    date_range: tuple[Any, Any] | None = None,
    countries: list[str] | None = None,
    products: list[str] | None = None,
    customers: list[str] | None = None,
) -> pd.DataFrame:
    """Filter transaction dataframe by date range, countries, products, and customers."""
    if df is None or df.empty:
        return pd.DataFrame()

    filtered = ensure_revenue_column(df)

    if date_range and "InvoiceDate" in filtered.columns:
        dates = pd.to_datetime(filtered["InvoiceDate"], errors="coerce")
        start_dt = pd.to_datetime(date_range[0])
        end_dt = pd.to_datetime(date_range[1]) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        filtered = filtered.loc[(dates >= start_dt) & (dates <= end_dt)]

    if countries and "Country" in filtered.columns:
        filtered = filtered.loc[filtered["Country"].isin(countries)]

    if products:
        prod_col = "Description" if "Description" in filtered.columns else ("StockCode" if "StockCode" in filtered.columns else None)
        if prod_col:
            filtered = filtered.loc[filtered[prod_col].astype(str).isin([str(p) for p in products])]

    if customers and "CustomerID" in filtered.columns:
        filtered = filtered.loc[filtered["CustomerID"].astype(str).isin([str(c) for c in customers])]

    return filtered.reset_index(drop=True)


def compute_kpis(df: pd.DataFrame) -> KPIStats:
    """Calculate core business KPIs strictly from fields present in the dataset."""
    if df is None or df.empty:
        return KPIStats(
            total_revenue=0.0,
            total_orders=0,
            total_customers=0,
            total_products=0,
            average_order_value=0.0,
            total_quantity_sold=0.0,
            total_transactions=0,
        )

    work = ensure_revenue_column(df)
    caps = get_dataset_capabilities(work)

    total_revenue = (
        float(pd.to_numeric(work["Revenue"], errors="coerce").fillna(0.0).sum())
        if "Revenue" in work.columns
        else 0.0
    )
    total_quantity = (
        float(pd.to_numeric(work["Quantity"], errors="coerce").fillna(0.0).sum())
        if caps.has_quantity
        else 0.0
    )

    total_orders = (
        int(work["InvoiceNo"].dropna().astype(str).nunique())
        if caps.has_orders
        else 0
    )

    total_customers = (
        int(work.loc[_valid_customer_mask(work), "CustomerID"].astype(str).nunique())
        if caps.has_customers
        else 0
    )

    if "StockCode" in work.columns and work["StockCode"].notna().any():
        total_products = int(work["StockCode"].dropna().astype(str).nunique())
    elif "Description" in work.columns and work["Description"].notna().any():
        total_products = int(work["Description"].dropna().astype(str).nunique())
    else:
        total_products = 0

    aov = total_revenue / total_orders if (caps.has_orders and total_orders > 0) else 0.0

    return KPIStats(
        total_revenue=round(total_revenue, 2),
        total_orders=total_orders,
        total_customers=total_customers,
        total_products=total_products,
        average_order_value=round(aov, 2),
        total_quantity_sold=round(total_quantity, 2),
        total_transactions=int(len(work)),
        has_revenue=caps.has_revenue,
        has_orders=caps.has_orders,
        has_customers=caps.has_customers,
        has_products=caps.has_products,
        has_quantity=caps.has_quantity,
    )


def compute_revenue_over_time(df: pd.DataFrame, granularity: str = "Daily") -> pd.DataFrame:
    """Aggregate revenue (and orders/units when supported) by Daily, Weekly, or Monthly periods."""
    if df is None or df.empty or "InvoiceDate" not in df.columns:
        return pd.DataFrame()

    work = ensure_revenue_column(df)
    if "Revenue" not in work.columns:
        return pd.DataFrame()

    work["InvoiceDate"] = pd.to_datetime(work["InvoiceDate"], errors="coerce")
    work = work.dropna(subset=["InvoiceDate"])
    if work.empty:
        return pd.DataFrame()

    caps = get_dataset_capabilities(work)

    if granularity == "Monthly":
        work["Period"] = work["InvoiceDate"].dt.to_period("M").dt.to_timestamp()
    elif granularity == "Weekly":
        work["Period"] = work["InvoiceDate"].dt.to_period("W").apply(lambda p: p.start_time)
    else:
        work["Period"] = work["InvoiceDate"].dt.floor("D")

    agg_dict: dict[str, Any] = {
        "Revenue": ("Revenue", "sum"),
        "Transactions": ("Revenue", "count"),
    }
    if caps.has_quantity:
        agg_dict["Quantity"] = ("Quantity", "sum")
    if caps.has_orders:
        agg_dict["Orders"] = ("InvoiceNo", "nunique")

    grouped = work.groupby("Period", as_index=False).agg(**agg_dict).sort_values("Period")
    grouped["Revenue"] = grouped["Revenue"].round(2)
    if "Orders" in grouped.columns:
        grouped["AOV"] = np.where(grouped["Orders"] > 0, (grouped["Revenue"] / grouped["Orders"]).round(2), 0.0)
    return grouped


def compute_monthly_trends(df: pd.DataFrame) -> pd.DataFrame:
    """Compute monthly revenue, MoM growth %, and optional order/customer volume."""
    if df is None or df.empty or "InvoiceDate" not in df.columns:
        return pd.DataFrame()

    work = ensure_revenue_column(df)
    if "Revenue" not in work.columns:
        return pd.DataFrame()

    work["InvoiceDate"] = pd.to_datetime(work["InvoiceDate"], errors="coerce")
    work = work.dropna(subset=["InvoiceDate"])
    if work.empty:
        return pd.DataFrame()

    caps = get_dataset_capabilities(work)
    work["Month"] = work["InvoiceDate"].dt.strftime("%Y-%m")

    agg_spec: dict[str, Any] = {
        "Revenue": ("Revenue", "sum"),
        "Transactions": ("Revenue", "count"),
    }
    if caps.has_quantity:
        agg_spec["Quantity"] = ("Quantity", "sum")
    if caps.has_orders:
        agg_spec["Orders"] = ("InvoiceNo", "nunique")
    if caps.has_customers:
        valid_cust = _valid_customer_mask(work)
        work["_ValidCustomer"] = np.where(valid_cust, work["CustomerID"].astype(str), None)
        agg_spec["Customers"] = ("_ValidCustomer", "nunique")

    monthly = work.groupby("Month", as_index=False).agg(**agg_spec).sort_values("Month").reset_index(drop=True)
    monthly["Revenue"] = monthly["Revenue"].round(2)
    if "Orders" in monthly.columns:
        monthly["AOV"] = np.where(monthly["Orders"] > 0, (monthly["Revenue"] / monthly["Orders"]).round(2), 0.0)
    monthly["MoM_Growth_Pct"] = (monthly["Revenue"].pct_change() * 100.0).round(2)
    return monthly


def compute_top_products(
    df: pd.DataFrame,
    top_n: int = 10,
    sort_by: str = "Revenue",
) -> pd.DataFrame:
    """Return top performing products ranked by Revenue or Quantity (when available)."""
    if df is None or df.empty:
        return pd.DataFrame()

    work = ensure_revenue_column(df)
    if "Revenue" not in work.columns:
        return pd.DataFrame()

    group_col = None
    if "Description" in work.columns and work["Description"].notna().any():
        group_col = "Description"
    elif "StockCode" in work.columns and work["StockCode"].notna().any():
        group_col = "StockCode"

    if group_col is None:
        return pd.DataFrame()

    caps = get_dataset_capabilities(work)
    total_rev = float(work["Revenue"].sum())
    agg_spec: dict[str, Any] = {
        "Revenue": ("Revenue", "sum"),
        "Transactions": ("Revenue", "count"),
    }
    if caps.has_quantity:
        agg_spec["Quantity"] = ("Quantity", "sum")
    if caps.has_orders:
        agg_spec["Orders"] = ("InvoiceNo", "nunique")
    if caps.has_unit_price:
        agg_spec["AvgUnitPrice"] = ("UnitPrice", "mean")
    if group_col == "Description" and "StockCode" in work.columns and work["StockCode"].notna().any():
        agg_spec["StockCode"] = ("StockCode", "first")

    grouped = work.groupby(group_col, as_index=False).agg(**agg_spec)
    if group_col != "Description":
        grouped = grouped.rename(columns={group_col: "Description"})

    sort_col = "Quantity" if (sort_by == "Quantity" and "Quantity" in grouped.columns) else "Revenue"
    grouped = grouped.sort_values(sort_col, ascending=False).head(top_n).reset_index(drop=True)
    grouped["Revenue"] = grouped["Revenue"].round(2)
    if "AvgUnitPrice" in grouped.columns:
        grouped["AvgUnitPrice"] = grouped["AvgUnitPrice"].round(2)
    grouped["RevenueSharePct"] = np.where(
        total_rev > 0, ((grouped["Revenue"] / total_rev) * 100.0).round(2), 0.0
    )
    return grouped


def compute_product_pareto(df: pd.DataFrame) -> pd.DataFrame:
    """Compute cumulative revenue share across all products (ABC concentration analysis)."""
    if df is None or df.empty:
        return pd.DataFrame()

    work = ensure_revenue_column(df)
    if "Revenue" not in work.columns:
        return pd.DataFrame()

    group_col = None
    if "Description" in work.columns and work["Description"].notna().any():
        group_col = "Description"
    elif "StockCode" in work.columns and work["StockCode"].notna().any():
        group_col = "StockCode"
    if group_col is None:
        return pd.DataFrame()

    agg_spec: dict[str, Any] = {"Revenue": ("Revenue", "sum")}
    if "Quantity" in work.columns and work["Quantity"].notna().any():
        agg_spec["Quantity"] = ("Quantity", "sum")

    prod = (
        work.groupby(group_col, as_index=False)
        .agg(**agg_spec)
        .sort_values("Revenue", ascending=False)
        .reset_index(drop=True)
    )
    if group_col != "Description":
        prod = prod.rename(columns={group_col: "Description"})

    total_rev = float(prod["Revenue"].sum())
    if total_rev <= 0:
        return prod

    prod["RevenueSharePct"] = (prod["Revenue"] / total_rev) * 100.0
    prod["CumulativeRevenuePct"] = prod["RevenueSharePct"].cumsum().round(2)
    prod["Rank"] = np.arange(1, len(prod) + 1)
    prod["ProductPct"] = ((prod["Rank"] / len(prod)) * 100.0).round(2)
    prod["ABC_Tier"] = np.where(
        prod["CumulativeRevenuePct"] <= 80.0,
        "A (Top 80% Revenue)",
        np.where(prod["CumulativeRevenuePct"] <= 95.0, "B (Next 15% Revenue)", "C (Bottom 5% Revenue)"),
    )
    return prod


def compute_country_performance(df: pd.DataFrame, top_n: int | None = None) -> pd.DataFrame:
    """Compute revenue and supported metrics by country."""
    if df is None or df.empty or "Country" not in df.columns or not df["Country"].notna().any():
        return pd.DataFrame()

    work = ensure_revenue_column(df)
    if "Revenue" not in work.columns:
        return pd.DataFrame()

    caps = get_dataset_capabilities(work)
    agg_spec: dict[str, Any] = {
        "Revenue": ("Revenue", "sum"),
        "Transactions": ("Revenue", "count"),
    }
    if caps.has_quantity:
        agg_spec["Quantity"] = ("Quantity", "sum")
    if caps.has_orders:
        agg_spec["Orders"] = ("InvoiceNo", "nunique")
    if caps.has_customers:
        valid_cust = _valid_customer_mask(work)
        work["_ValidCustomer"] = np.where(valid_cust, work["CustomerID"].astype(str), None)
        agg_spec["Customers"] = ("_ValidCustomer", "nunique")

    grouped = (
        work.groupby("Country", as_index=False)
        .agg(**agg_spec)
        .sort_values("Revenue", ascending=False)
        .reset_index(drop=True)
    )

    total_rev = float(grouped["Revenue"].sum())
    grouped["Revenue"] = grouped["Revenue"].round(2)
    if "Orders" in grouped.columns:
        grouped["AOV"] = np.where(grouped["Orders"] > 0, (grouped["Revenue"] / grouped["Orders"]).round(2), 0.0)
    grouped["RevenueSharePct"] = np.where(
        total_rev > 0, ((grouped["Revenue"] / total_rev) * 100.0).round(2), 0.0
    )

    if top_n is not None:
        return grouped.head(top_n)
    return grouped


def compute_weekday_sales(df: pd.DataFrame) -> pd.DataFrame:
    """Compute sales performance aggregated by day of week (Monday through Sunday)."""
    if df is None or df.empty or "InvoiceDate" not in df.columns:
        return pd.DataFrame()

    work = ensure_revenue_column(df)
    if "Revenue" not in work.columns:
        return pd.DataFrame()

    work["InvoiceDate"] = pd.to_datetime(work["InvoiceDate"], errors="coerce")
    work = work.dropna(subset=["InvoiceDate"])
    if work.empty:
        return pd.DataFrame()

    caps = get_dataset_capabilities(work)
    work["WeekdayNum"] = work["InvoiceDate"].dt.day_of_week
    work["Weekday"] = work["InvoiceDate"].dt.day_name()

    agg_spec: dict[str, Any] = {
        "Revenue": ("Revenue", "sum"),
        "Transactions": ("Revenue", "count"),
    }
    if caps.has_quantity:
        agg_spec["Quantity"] = ("Quantity", "sum")
    if caps.has_orders:
        agg_spec["Orders"] = ("InvoiceNo", "nunique")

    grouped = (
        work.groupby(["WeekdayNum", "Weekday"], as_index=False)
        .agg(**agg_spec)
        .sort_values("WeekdayNum")
        .reset_index(drop=True)
    )
    grouped["Revenue"] = grouped["Revenue"].round(2)
    if "Orders" in grouped.columns:
        grouped["AOV"] = np.where(grouped["Orders"] > 0, (grouped["Revenue"] / grouped["Orders"]).round(2), 0.0)
    return grouped


def compute_hourly_sales(df: pd.DataFrame) -> pd.DataFrame:
    """Compute sales activity by hour of day when timestamps include hours."""
    if df is None or df.empty or "InvoiceDate" not in df.columns:
        return pd.DataFrame()

    work = ensure_revenue_column(df)
    if "Revenue" not in work.columns:
        return pd.DataFrame()

    work["InvoiceDate"] = pd.to_datetime(work["InvoiceDate"], errors="coerce")
    work = work.dropna(subset=["InvoiceDate"])
    if work.empty:
        return pd.DataFrame()

    caps = get_dataset_capabilities(work)
    work["Hour"] = work["InvoiceDate"].dt.hour

    agg_spec: dict[str, Any] = {
        "Revenue": ("Revenue", "sum"),
        "Transactions": ("Revenue", "count"),
    }
    if caps.has_orders:
        agg_spec["Orders"] = ("InvoiceNo", "nunique")

    grouped = (
        work.groupby("Hour", as_index=False)
        .agg(**agg_spec)
        .sort_values("Hour")
        .reset_index(drop=True)
    )
    grouped["Revenue"] = grouped["Revenue"].round(2)
    return grouped


def compute_customer_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate purchasing metrics per identified customer using only available fields."""
    if df is None or df.empty or "CustomerID" not in df.columns:
        return pd.DataFrame()

    work = ensure_revenue_column(df)
    if "Revenue" not in work.columns:
        return pd.DataFrame()

    mask = _valid_customer_mask(work)
    work = work.loc[mask].copy()
    if work.empty:
        return pd.DataFrame()

    caps = get_dataset_capabilities(work)
    work["CustomerID"] = work["CustomerID"].astype(str).str.strip()
    if caps.has_dates:
        work["InvoiceDate"] = pd.to_datetime(work["InvoiceDate"], errors="coerce")

    agg_spec: dict[str, Any] = {
        "TotalSpend": ("Revenue", "sum"),
        "Transactions": ("Revenue", "count"),
    }
    if caps.has_orders:
        agg_spec["Orders"] = ("InvoiceNo", "nunique")
    if caps.has_quantity:
        agg_spec["TotalUnits"] = ("Quantity", "sum")
    if caps.has_countries:
        agg_spec["Country"] = ("Country", "first")
    if caps.has_dates:
        agg_spec["FirstPurchase"] = ("InvoiceDate", "min")
        agg_spec["LastPurchase"] = ("InvoiceDate", "max")

    summary = (
        work.groupby("CustomerID", as_index=False)
        .agg(**agg_spec)
        .sort_values("TotalSpend", ascending=False)
        .reset_index(drop=True)
    )
    summary["TotalSpend"] = summary["TotalSpend"].round(2)
    if "Orders" in summary.columns:
        summary["AvgOrderValue"] = np.where(
            summary["Orders"] > 0, (summary["TotalSpend"] / summary["Orders"]).round(2), 0.0
        )
    return summary


def compute_repeat_customer_analysis(df: pd.DataFrame) -> dict[str, Any]:
    """Compare one-time buyers against repeat customers (requires CustomerID and InvoiceNo)."""
    summary = compute_customer_summary(df)
    if summary.empty or "Orders" not in summary.columns:
        return {
            "orders_available": False,
            "total_identified_customers": int(len(summary)) if not summary.empty else 0,
            "one_time_customers": 0,
            "repeat_customers": 0,
            "repeat_rate_pct": 0.0,
            "one_time_revenue": 0.0,
            "repeat_revenue": 0.0,
            "repeat_revenue_share_pct": 0.0,
            "breakdown_df": pd.DataFrame(),
        }

    summary["BuyerType"] = np.where(summary["Orders"] >= 2, "Repeat Customer (2+ Orders)", "One-Time Buyer (1 Order)")
    breakdown = (
        summary.groupby("BuyerType", as_index=False)
        .agg(
            Customers=("CustomerID", "count"),
            TotalRevenue=("TotalSpend", "sum"),
            AvgSpendPerCustomer=("TotalSpend", "mean"),
            AvgOrders=("Orders", "mean"),
        )
    )
    total_cust = int(len(summary))
    total_rev = float(summary["TotalSpend"].sum())
    breakdown["CustomerSharePct"] = ((breakdown["Customers"] / total_cust) * 100.0).round(2) if total_cust > 0 else 0.0
    breakdown["RevenueSharePct"] = ((breakdown["TotalRevenue"] / total_rev) * 100.0).round(2) if total_rev > 0 else 0.0
    breakdown["TotalRevenue"] = breakdown["TotalRevenue"].round(2)
    breakdown["AvgSpendPerCustomer"] = breakdown["AvgSpendPerCustomer"].round(2)
    breakdown["AvgOrders"] = breakdown["AvgOrders"].round(2)

    repeat_row = breakdown.loc[breakdown["BuyerType"] == "Repeat Customer (2+ Orders)"]
    one_time_row = breakdown.loc[breakdown["BuyerType"] == "One-Time Buyer (1 Order)"]

    repeat_count = int(repeat_row["Customers"].iloc[0]) if not repeat_row.empty else 0
    one_time_count = int(one_time_row["Customers"].iloc[0]) if not one_time_row.empty else 0
    repeat_rev = float(repeat_row["TotalRevenue"].iloc[0]) if not repeat_row.empty else 0.0
    one_time_rev = float(one_time_row["TotalRevenue"].iloc[0]) if not one_time_row.empty else 0.0

    return {
        "orders_available": True,
        "total_identified_customers": total_cust,
        "one_time_customers": one_time_count,
        "repeat_customers": repeat_count,
        "repeat_rate_pct": round((repeat_count / total_cust) * 100.0, 2) if total_cust > 0 else 0.0,
        "one_time_revenue": round(one_time_rev, 2),
        "repeat_revenue": round(repeat_rev, 2),
        "repeat_revenue_share_pct": round((repeat_rev / total_rev) * 100.0, 2) if total_rev > 0 else 0.0,
        "breakdown_df": breakdown,
    }


def _score_series(series: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """Assign 1..5 quantile scores robustly even with ties or small customer counts."""
    n = len(series)
    if n == 0:
        return pd.Series(dtype=int)
    if n < 5 or series.nunique() == 1:
        ranked = series.rank(method="average", ascending=higher_is_better)
        scaled = np.ceil((ranked / max(n, 1)) * 5).clip(1, 5).astype(int)
        return pd.Series(scaled, index=series.index)

    ranked = series.rank(method="first", ascending=True)
    labels = [1, 2, 3, 4, 5] if higher_is_better else [5, 4, 3, 2, 1]
    return pd.qcut(ranked, q=5, labels=labels).astype(int)


def _assign_rfm_segment(row: pd.Series) -> str:
    """Map R, F, M scores (1..5) to standard CRM customer segments."""
    r = int(row["R_Score"])
    f = int(row["F_Score"])
    m = int(row["M_Score"])

    if r >= 4 and f >= 4 and m >= 4:
        return "Champions"
    if r >= 3 and f >= 3:
        return "Loyal Customers"
    if r >= 4 and f <= 2:
        return "Recent & Potential"
    if r >= 3 and m >= 3:
        return "Promising"
    if r <= 2 and f >= 3:
        return "At Risk"
    if r <= 2 and f <= 2 and m >= 3:
        return "Cannot Lose Them"
    if r == 3 and f <= 2:
        return "Need Attention"
    return "Hibernating"


def compute_rfm_segmentation(
    df: pd.DataFrame,
    reference_date: pd.Timestamp | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute Recency, Frequency, Monetary (RFM) customer scores and segments.

    Requires ``CustomerID``, ``InvoiceDate``, and ``InvoiceNo`` (for true order frequency).
    Returns ``(rfm_customers_df, segment_summary_df)``.
    """
    if (
        df is None
        or df.empty
        or "CustomerID" not in df.columns
        or "InvoiceDate" not in df.columns
        or "InvoiceNo" not in df.columns
        or not df["InvoiceNo"].notna().any()
    ):
        return pd.DataFrame(), pd.DataFrame()

    work = ensure_revenue_column(df)
    if "Revenue" not in work.columns:
        return pd.DataFrame(), pd.DataFrame()

    mask = _valid_customer_mask(work)
    work = work.loc[mask].copy()
    if work.empty:
        return pd.DataFrame(), pd.DataFrame()

    work["InvoiceDate"] = pd.to_datetime(work["InvoiceDate"], errors="coerce")
    work = work.dropna(subset=["InvoiceDate"])
    if work.empty:
        return pd.DataFrame(), pd.DataFrame()

    work["CustomerID"] = work["CustomerID"].astype(str).str.strip()
    ref_dt = reference_date if reference_date is not None else (work["InvoiceDate"].max() + pd.Timedelta(days=1))

    rfm = work.groupby("CustomerID", as_index=False).agg(
        LastPurchase=("InvoiceDate", "max"),
        Frequency=("InvoiceNo", "nunique"),
        Monetary=("Revenue", "sum"),
    )
    rfm["Recency"] = (ref_dt - rfm["LastPurchase"]).dt.days.clip(lower=0).astype(int)
    rfm["Monetary"] = rfm["Monetary"].round(2)

    rfm["R_Score"] = _score_series(rfm["Recency"], higher_is_better=False)
    rfm["F_Score"] = _score_series(rfm["Frequency"], higher_is_better=True)
    rfm["M_Score"] = _score_series(rfm["Monetary"], higher_is_better=True)
    rfm["RFM_Score"] = (
        rfm["R_Score"].astype(str) + rfm["F_Score"].astype(str) + rfm["M_Score"].astype(str)
    )
    rfm["RFM_Total"] = rfm["R_Score"] + rfm["F_Score"] + rfm["M_Score"]
    rfm["Segment"] = rfm.apply(_assign_rfm_segment, axis=1)

    total_rev = float(rfm["Monetary"].sum())
    total_cust = int(len(rfm))

    segment_summary = (
        rfm.groupby("Segment", as_index=False)
        .agg(
            Customers=("CustomerID", "count"),
            TotalRevenue=("Monetary", "sum"),
            AvgMonetary=("Monetary", "mean"),
            AvgFrequency=("Frequency", "mean"),
            AvgRecencyDays=("Recency", "mean"),
        )
        .sort_values("TotalRevenue", ascending=False)
        .reset_index(drop=True)
    )
    segment_summary["CustomerSharePct"] = (
        ((segment_summary["Customers"] / total_cust) * 100.0).round(2) if total_cust > 0 else 0.0
    )
    segment_summary["RevenueSharePct"] = (
        ((segment_summary["TotalRevenue"] / total_rev) * 100.0).round(2) if total_rev > 0 else 0.0
    )
    segment_summary["TotalRevenue"] = segment_summary["TotalRevenue"].round(2)
    segment_summary["AvgMonetary"] = segment_summary["AvgMonetary"].round(2)
    segment_summary["AvgFrequency"] = segment_summary["AvgFrequency"].round(2)
    segment_summary["AvgRecencyDays"] = segment_summary["AvgRecencyDays"].round(1)

    return rfm.sort_values("Monetary", ascending=False).reset_index(drop=True), segment_summary
