"""Tests for the independent data cleaning engine."""

from __future__ import annotations

import pandas as pd

from src.data_cleaning import CleaningConfig, clean_retail_data, preview_cleaning


def _sample_dirty_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "InvoiceNo": ["10001", "10001", "C10002", "10003", "10004", "10005", "10006"],
            "StockCode": ["A1", "A1", "A2", "A3", "A4", "A5", "A6"],
            "Description": ["  Lamp  ", "  Lamp  ", "Return", "Mug", "Pen", "Notebook", None],
            "Quantity": [2, 2, -1, 0, 5, 3, 2],
            "InvoiceDate": [
                "2025-01-10 10:00:00",
                "2025-01-10 10:00:00",
                "2025-01-10 11:00:00",
                "2025-01-11 09:00:00",
                "2025-01-12 14:00:00",
                "invalid_date",
                "2025-01-15 16:00:00",
            ],
            "UnitPrice": [15.0, 15.0, 15.0, 8.0, 0.0, 4.0, 10.0],
            "CustomerID": [12345.0, 12345.0, 12345.0, 12346.0, 12347.0, 12348.0, None],
            "Country": ["United Kingdom", "United Kingdom", "United Kingdom", "France", "Germany", "Spain", "UK"],
        }
    )


def test_preview_cleaning_does_not_mutate_and_flags_rows() -> None:
    raw = _sample_dirty_df()
    raw_copy = raw.copy(deep=True)

    cleaned, report, flagged = preview_cleaning(raw, CleaningConfig())
    pd.testing.assert_frame_equal(raw, raw_copy)

    assert report.raw_rows == 7
    assert report.duplicates_removed == 1
    assert report.cancelled_invoices_removed == 1
    assert report.invalid_quantity_removed == 1
    assert report.invalid_price_removed == 1
    assert report.invalid_dates_removed == 1
    assert report.cleaned_rows == 2
    assert len(flagged) == 5
    assert "FlagReason" in flagged.columns
    assert "Guest / Unregistered" in cleaned["CustomerID"].values


def test_clean_retail_data_drop_missing_customer_option() -> None:
    raw = _sample_dirty_df()
    cfg = CleaningConfig(drop_missing_customer_id=True, fill_missing_customer_id=False)
    cleaned, report = clean_retail_data(raw, config=cfg)

    assert report.missing_customer_id_removed == 1
    assert len(cleaned) == 1
    assert cleaned["CustomerID"].iloc[0] == "12345"
    assert cleaned["Revenue"].iloc[0] == 30.0
