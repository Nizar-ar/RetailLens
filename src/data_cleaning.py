"""Independent, configurable data cleaning engine for RetailLens."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from src.column_mapper import clean_numeric_series
from src.config import get_logger
from src.data_loader import standardize_column_names

logger = get_logger("retaillens.data_cleaning")


@dataclass
class CleaningConfig:
    """Configuration flags controlling how raw retail transactions are cleaned."""

    standardize_columns: bool = True
    remove_duplicates: bool = True
    remove_cancelled_invoices: bool = True
    remove_non_positive_quantity: bool = True
    remove_non_positive_price: bool = True
    remove_non_positive_revenue: bool = True
    drop_missing_description: bool = False
    drop_missing_customer_id: bool = False
    fill_missing_customer_id: bool = True
    missing_customer_label: str = "Guest / Unregistered"
    drop_invalid_dates: bool = True
    trim_text_columns: bool = True


@dataclass
class CleaningReport:
    """Structured audit trail of cleaning actions and before/after dataset health."""

    raw_rows: int
    cleaned_rows: int
    rows_removed: int
    retention_rate_pct: float
    duplicates_removed: int = 0
    cancelled_invoices_removed: int = 0
    non_numeric_or_missing_core_removed: int = 0
    invalid_quantity_removed: int = 0
    invalid_price_removed: int = 0
    invalid_revenue_removed: int = 0
    missing_description_removed: int = 0
    missing_customer_id_detected: int = 0
    missing_customer_id_removed: int = 0
    invalid_dates_removed: int = 0
    cleaned_total_revenue: float = 0.0
    column_mapping: dict[str, str] = field(default_factory=dict)
    missing_before: dict[str, int] = field(default_factory=dict)
    missing_after: dict[str, int] = field(default_factory=dict)
    dtypes_before: dict[str, str] = field(default_factory=dict)
    dtypes_after: dict[str, str] = field(default_factory=dict)
    applied_rules: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize report to a JSON-compatible dictionary."""
        return asdict(self)


def _clean_single_customer_id(val: Any) -> str:
    """Normalize a single non-null CustomerID value."""
    if isinstance(val, (int, np.integer)):
        return str(int(val))
    if isinstance(val, (float, np.floating)):
        if np.isfinite(val) and float(val).is_integer():
            return str(int(val))
        return str(val)
    text = str(val).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def _format_customer_id_series(series: pd.Series) -> pd.Series:
    """Normalize CustomerID values (removing trailing '.0' from float-parsed IDs)."""
    values = [
        np.nan if pd.isna(val) else _clean_single_customer_id(val)
        for val in series.tolist()
    ]
    return pd.Series(values, index=series.index, dtype="object")


def _run_cleaning_pipeline(
    df: pd.DataFrame,
    config: CleaningConfig | None = None,
    collect_flagged: bool = False,
    flagged_limit: int = 100,
) -> tuple[pd.DataFrame, CleaningReport, pd.DataFrame]:
    """Execute the cleaning pipeline and optionally collect sample flagged rows."""
    cfg = config or CleaningConfig()
    if df is None or df.empty:
        empty_report = CleaningReport(raw_rows=0, cleaned_rows=0, rows_removed=0, retention_rate_pct=0.0)
        return pd.DataFrame(), empty_report, pd.DataFrame()

    working = df.copy()
    column_mapping: dict[str, str] = {}
    if cfg.standardize_columns:
        working, column_mapping = standardize_column_names(working)

    raw_rows = int(len(working))
    missing_before = {str(col): int(working[col].isna().sum()) for col in working.columns}
    dtypes_before = {str(col): str(working[col].dtype) for col in working.columns}

    applied_rules: list[str] = []
    flagged_chunks: list[pd.DataFrame] = []

    def _record_flagged(mask: pd.Series, reason: str) -> None:
        if not collect_flagged or not mask.any():
            return
        remaining_slots = flagged_limit - sum(len(chunk) for chunk in flagged_chunks)
        if remaining_slots <= 0:
            return
        subset = working.loc[mask].head(remaining_slots).copy()
        subset.insert(0, "FlagReason", reason)
        flagged_chunks.append(subset)

    if cfg.trim_text_columns:
        object_cols = [
            col for col in working.columns
            if pd.api.types.is_string_dtype(working[col]) or working[col].dtype == object
        ]
        empty_markers = {"", "nan", "None", "NULL", "null"}
        for col in object_cols:
            cleaned_vals = []
            for val in working[col].tolist():
                if pd.isna(val):
                    cleaned_vals.append(np.nan)
                elif isinstance(val, str):
                    stripped = val.strip()
                    cleaned_vals.append(np.nan if stripped in empty_markers else stripped)
                else:
                    cleaned_vals.append(val)
            working[col] = pd.Series(cleaned_vals, index=working.index, dtype="object")
        applied_rules.append("Trimmed whitespace and normalized empty string markers")

    # Track customer ID nulls before modifications
    missing_customer_detected = int(working["CustomerID"].isna().sum()) if "CustomerID" in working.columns else 0

    # 1. Exact duplicate removal
    duplicates_removed = 0
    if cfg.remove_duplicates:
        dup_mask = working.duplicated(keep="first")
        duplicates_removed = int(dup_mask.sum())
        if duplicates_removed > 0:
            _record_flagged(dup_mask, "Exact duplicate record")
            working = working.loc[~dup_mask].copy()
        applied_rules.append("Removed exact duplicate rows")

    # 2. Convert Quantity, UnitPrice, and Revenue (whichever exist) to numeric and drop missing/non-numeric core values
    non_numeric_core_removed = 0
    for core_col in ("Quantity", "UnitPrice", "Revenue"):
        if core_col in working.columns:
            working[core_col] = clean_numeric_series(working[core_col])

    core_cols_present = [c for c in ("Quantity", "UnitPrice", "Revenue") if c in working.columns]
    if core_cols_present:
        missing_core_mask = working[core_cols_present].isna().any(axis=1)
        non_numeric_core_removed = int(missing_core_mask.sum())
        if non_numeric_core_removed > 0:
            _record_flagged(
                missing_core_mask,
                f"Missing or non-numeric core field ({', '.join(core_cols_present)})",
            )
            working = working.loc[~missing_core_mask].copy()
        applied_rules.append(
            f"Validated numeric {', '.join(core_cols_present)} and removed null/non-numeric entries"
        )

    # 3. Cancelled invoices (e.g., UCI Online Retail invoices starting with 'C')
    cancelled_removed = 0
    if cfg.remove_cancelled_invoices and "InvoiceNo" in working.columns:
        inv_str = working["InvoiceNo"].astype(str).str.strip().str.upper()
        cancel_mask = inv_str.str.startswith("C", na=False)
        cancelled_removed = int(cancel_mask.sum())
        if cancelled_removed > 0:
            _record_flagged(cancel_mask, "Cancelled invoice (starts with 'C')")
            working = working.loc[~cancel_mask].copy()
        applied_rules.append("Removed cancelled credit-note invoices ('C*')")

    # 4. Negative or zero quantities
    invalid_qty_removed = 0
    if cfg.remove_non_positive_quantity and "Quantity" in working.columns:
        qty_mask = working["Quantity"] <= 0
        invalid_qty_removed = int(qty_mask.sum())
        if invalid_qty_removed > 0:
            _record_flagged(qty_mask, "Non-positive Quantity (<= 0)")
            working = working.loc[~qty_mask].copy()
        applied_rules.append("Removed transactions with Quantity <= 0")

    # 5. Zero or negative unit prices
    invalid_price_removed = 0
    if cfg.remove_non_positive_price and "UnitPrice" in working.columns:
        price_mask = working["UnitPrice"] <= 0
        invalid_price_removed = int(price_mask.sum())
        if invalid_price_removed > 0:
            _record_flagged(price_mask, "Invalid UnitPrice (<= 0)")
            working = working.loc[~price_mask].copy()
        applied_rules.append("Removed transactions with UnitPrice <= 0")

    # 5b. Zero or negative direct Revenue (when Revenue exists in dataset)
    invalid_revenue_removed = 0
    if cfg.remove_non_positive_revenue and "Revenue" in working.columns:
        rev_mask = working["Revenue"] <= 0
        invalid_revenue_removed = int(rev_mask.sum())
        if invalid_revenue_removed > 0:
            _record_flagged(rev_mask, "Non-positive Revenue (<= 0)")
            working = working.loc[~rev_mask].copy()
        applied_rules.append("Removed transactions with Revenue <= 0")

    # 6. Convert InvoiceDate to datetime
    invalid_dates_removed = 0
    if "InvoiceDate" in working.columns:
        working["InvoiceDate"] = pd.to_datetime(working["InvoiceDate"], errors="coerce")
        if cfg.drop_invalid_dates:
            bad_date_mask = working["InvoiceDate"].isna()
            invalid_dates_removed = int(bad_date_mask.sum())
            if invalid_dates_removed > 0:
                _record_flagged(bad_date_mask, "Invalid or missing InvoiceDate")
                working = working.loc[~bad_date_mask].copy()
            applied_rules.append("Parsed InvoiceDate to datetime and dropped invalid dates")
        else:
            applied_rules.append("Parsed InvoiceDate to datetime")

    # 7. Description missing handling (only if column exists)
    missing_desc_removed = 0
    if "Description" in working.columns:
        if cfg.drop_missing_description:
            desc_mask = working["Description"].isna()
            missing_desc_removed = int(desc_mask.sum())
            if missing_desc_removed > 0:
                _record_flagged(desc_mask, "Missing product Description")
                working = working.loc[~desc_mask].copy()
            applied_rules.append("Removed rows with missing product Description")
        else:
            working["Description"] = working["Description"].fillna("Unspecified Product")

    # 8. CustomerID normalization & missing handling (only if column exists)
    missing_customer_removed = 0
    if "CustomerID" in working.columns:
        working["CustomerID"] = _format_customer_id_series(working["CustomerID"])
        if cfg.drop_missing_customer_id:
            cust_mask = working["CustomerID"].isna()
            missing_customer_removed = int(cust_mask.sum())
            if missing_customer_removed > 0:
                _record_flagged(cust_mask, "Missing CustomerID")
                working = working.loc[~cust_mask].copy()
            applied_rules.append("Removed rows with missing CustomerID")
        elif cfg.fill_missing_customer_id:
            working["CustomerID"] = working["CustomerID"].fillna(cfg.missing_customer_label)
            applied_rules.append(f"Labeled missing CustomerID as '{cfg.missing_customer_label}'")

    # 9. Country normalization (only if column exists)
    if "Country" in working.columns:
        working["Country"] = working["Country"].fillna("Unspecified").astype(str).str.strip()

    # 10. Compute Revenue only if not directly provided and Quantity + UnitPrice exist
    if "Revenue" not in working.columns and {"Quantity", "UnitPrice"}.issubset(working.columns):
        working["Revenue"] = (working["Quantity"] * working["UnitPrice"]).round(4)
        applied_rules.append("Computed Revenue = Quantity * UnitPrice")
    elif "Revenue" in working.columns:
        working["Revenue"] = working["Revenue"].round(4)

    working = working.reset_index(drop=True)

    cleaned_rows = int(len(working))
    rows_removed = raw_rows - cleaned_rows
    retention_rate = round((cleaned_rows / raw_rows) * 100.0, 2) if raw_rows > 0 else 0.0
    total_revenue = float(working["Revenue"].sum()) if "Revenue" in working.columns and cleaned_rows > 0 else 0.0

    missing_after = {str(col): int(working[col].isna().sum()) for col in working.columns}
    dtypes_after = {str(col): str(working[col].dtype) for col in working.columns}

    report = CleaningReport(
        raw_rows=raw_rows,
        cleaned_rows=cleaned_rows,
        rows_removed=rows_removed,
        retention_rate_pct=retention_rate,
        duplicates_removed=duplicates_removed,
        cancelled_invoices_removed=cancelled_removed,
        non_numeric_or_missing_core_removed=non_numeric_core_removed,
        invalid_quantity_removed=invalid_qty_removed,
        invalid_price_removed=invalid_price_removed,
        invalid_revenue_removed=invalid_revenue_removed,
        missing_description_removed=missing_desc_removed,
        missing_customer_id_detected=missing_customer_detected,
        missing_customer_id_removed=missing_customer_removed,
        invalid_dates_removed=invalid_dates_removed,
        cleaned_total_revenue=round(total_revenue, 2),
        column_mapping=column_mapping,
        missing_before=missing_before,
        missing_after=missing_after,
        dtypes_before=dtypes_before,
        dtypes_after=dtypes_after,
        applied_rules=applied_rules,
    )

    flagged_df = pd.concat(flagged_chunks, ignore_index=True) if flagged_chunks else pd.DataFrame()
    return working, report, flagged_df


def preview_cleaning(
    df: pd.DataFrame,
    config: CleaningConfig | None = None,
    flagged_limit: int = 100,
) -> tuple[pd.DataFrame, CleaningReport, pd.DataFrame]:
    """Preview the impact of data cleaning without mutating the source dataframe."""
    return _run_cleaning_pipeline(df, config=config, collect_flagged=True, flagged_limit=flagged_limit)


def clean_retail_data(
    df: pd.DataFrame,
    config: CleaningConfig | None = None,
) -> tuple[pd.DataFrame, CleaningReport]:
    """Clean a retail transactions dataframe and generate an audit report."""
    cleaned_df, report, _ = _run_cleaning_pipeline(df, config=config, collect_flagged=False)
    logger.info(
        "Cleaned dataset: %d -> %d rows (%d removed, %.2f%% retained)",
        report.raw_rows,
        report.cleaned_rows,
        report.rows_removed,
        report.retention_rate_pct,
    )
    return cleaned_df, report
