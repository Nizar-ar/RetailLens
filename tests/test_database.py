"""Tests for SQLite database persistence, management, and read-only SQL queries."""

from __future__ import annotations

import pandas as pd
import pytest

from src.database import (
    DatabaseError,
    delete_dataset,
    execute_read_query,
    get_active_dataset,
    init_db,
    list_datasets,
    save_dataset,
    set_active_dataset,
    update_dataset_cleaning,
)


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "InvoiceNo": ["101", "102"],
            "StockCode": ["SKU1", "SKU2"],
            "Description": ["Item One", "Item Two"],
            "Quantity": [2, 3],
            "InvoiceDate": ["2025-01-01 10:00:00", "2025-01-02 11:30:00"],
            "UnitPrice": [10.0, 20.0],
            "CustomerID": ["C10", "C20"],
            "Country": ["United Kingdom", "Germany"],
        }
    )


def test_database_crud_lifecycle(tmp_path) -> None:
    db_file = tmp_path / "test_retail.db"
    init_db(db_file)

    ds1_id = save_dataset(
        name="Dataset One",
        file_name="one.csv",
        file_format="CSV",
        df=_sample_df(),
        raw_rows=3,
        cleaning_status="Cleaned",
        db_path=db_file,
    )
    ds2_id = save_dataset(
        name="Dataset Two",
        file_name="two.xlsx",
        file_format="XLSX",
        df=_sample_df().iloc[[0]],
        raw_rows=1,
        cleaning_status="Raw",
        set_active=True,
        db_path=db_file,
    )

    datasets = list_datasets(db_file)
    assert len(datasets) == 2

    active_meta, active_df = get_active_dataset(db_file)
    assert active_meta is not None
    assert active_meta["id"] == ds2_id
    assert len(active_df) == 1

    # Switch active back to ds1 and update cleaning
    set_active_dataset(ds1_id, db_path=db_file)
    update_dataset_cleaning(ds1_id, _sample_df().iloc[[1]], {"cleaned_rows": 1}, db_path=db_file)
    active_meta2, active_df2 = get_active_dataset(db_file)
    assert active_meta2 is not None
    assert active_meta2["id"] == ds1_id
    assert len(active_df2) == 1
    assert active_df2["Revenue"].iloc[0] == pytest.approx(60.0)

    # Delete ds1 -> ds2 should become active automatically
    delete_dataset(ds1_id, db_path=db_file)
    active_meta3, _ = get_active_dataset(db_file)
    assert active_meta3 is not None
    assert active_meta3["id"] == ds2_id


def test_execute_read_query_supports_cte_and_blocks_mutations(tmp_path) -> None:
    db_file = tmp_path / "test_sql.db"
    save_dataset(
        name="SQL Test",
        file_name="sql.csv",
        file_format="CSV",
        df=_sample_df(),
        raw_rows=2,
        db_path=db_file,
    )

    cte_res = execute_read_query(
        """
        WITH country_rev AS (
            SELECT country, SUM(revenue) AS rev FROM transactions GROUP BY country
        )
        SELECT * FROM country_rev ORDER BY rev DESC;
        """,
        db_path=db_file,
    )
    assert len(cte_res) == 2
    assert cte_res.iloc[0]["country"] == "Germany"

    with pytest.raises(DatabaseError):
        execute_read_query("DELETE FROM transactions;", db_path=db_file)

    with pytest.raises(DatabaseError):
        execute_read_query("DROP TABLE datasets;", db_path=db_file)
