"""Tests for data loading, validation, column standardization, and profiling."""

from __future__ import annotations

import io

import pandas as pd
import pytest

from src.data_loader import DataLoadError, load_dataset_file, profile_dataframe, validate_dataset


def test_load_csv_utf8_and_latin1(tmp_path) -> None:
    csv_path = tmp_path / "sample.csv"
    df_src = pd.DataFrame(
        {
            "Invoice No": ["1001", "1002"],
            "Description": ["Café Mug", "Tea Cup"],
            "Quantity": [2, 3],
            "Unit Price": [5.5, 4.0],
        }
    )
    csv_path.write_bytes(df_src.to_csv(index=False).encode("latin1"))

    loaded, meta = load_dataset_file(csv_path)
    assert len(loaded) == 2
    assert meta["file_format"] == "CSV"

    std_df, validation = validate_dataset(loaded)
    assert validation.is_valid
    assert "InvoiceNo" in std_df.columns
    assert "UnitPrice" in std_df.columns


def test_load_excel_xlsx(tmp_path) -> None:
    xlsx_path = tmp_path / "sample.xlsx"
    df_src = pd.DataFrame(
        {
            "InvoiceNo": ["5001", "5002"],
            "Quantity": [4, 1],
            "UnitPrice": [12.0, 25.0],
            "Country": ["United Kingdom", "France"],
        }
    )
    df_src.to_excel(xlsx_path, index=False, engine="openpyxl")

    loaded, meta = load_dataset_file(xlsx_path)
    assert len(loaded) == 2
    assert meta["file_format"] == "XLSX"


def test_load_rejects_empty_and_unsupported_files(tmp_path) -> None:
    bad_ext = tmp_path / "data.txt"
    bad_ext.write_text("hello", encoding="utf-8")
    with pytest.raises(DataLoadError):
        load_dataset_file(bad_ext)

    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_bytes(b"")
    with pytest.raises(DataLoadError):
        load_dataset_file(empty_csv)


def test_validate_dataset_detects_missing_required_columns() -> None:
    df = pd.DataFrame({"InvoiceNo": ["1"], "Description": ["Item"]})
    _, result = validate_dataset(df)
    assert not result.is_valid
    assert any("Quantity" in err for err in result.errors)


def test_profile_dataframe_metrics() -> None:
    df = pd.DataFrame(
        {
            "InvoiceNo": ["100", "100", "C101", "102"],
            "Quantity": [2, 2, -1, 0],
            "UnitPrice": [10.0, 10.0, 5.0, 0.0],
            "InvoiceDate": ["2025-01-01", "2025-01-01", "2025-01-02", "not-a-date"],
        }
    )
    profile = profile_dataframe(df)
    assert profile.row_count == 4
    assert profile.duplicate_rows == 1
    assert profile.negative_quantity_rows == 1
    assert profile.zero_quantity_rows == 1
    assert profile.invalid_price_rows == 1
    assert profile.cancelled_invoice_rows == 1
    assert profile.unparseable_date_rows == 1
