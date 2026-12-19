"""SQLite persistence, analytical query execution, and dataset registry for RetailLens."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

from src.config import DEFAULT_DB_PATH, ensure_directories, get_logger

logger = get_logger("retaillens.database")


class DatabaseError(Exception):
    """Raised when a SQLite operation or analytical query fails."""


_DB_TO_CANONICAL: dict[str, str] = {
    "invoice_no": "InvoiceNo",
    "stock_code": "StockCode",
    "description": "Description",
    "quantity": "Quantity",
    "invoice_date": "InvoiceDate",
    "unit_price": "UnitPrice",
    "customer_id": "CustomerID",
    "country": "Country",
    "revenue": "Revenue",
}


@contextmanager
def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    """Yield a configured SQLite connection with foreign keys enabled."""
    ensure_directories()
    resolved_path = Path(db_path)
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(resolved_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        if conn is not None:
            conn.rollback()
        logger.exception("SQLite error on %s: %s", resolved_path, exc)
        raise DatabaseError(f"Database operation failed: {exc}") from exc
    finally:
        if conn is not None:
            conn.close()


def init_db(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Create database tables and analytical indexes if they do not exist."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS datasets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                file_name TEXT NOT NULL,
                file_format TEXT NOT NULL,
                uploaded_at TEXT NOT NULL,
                raw_rows INTEGER NOT NULL,
                cleaned_rows INTEGER NOT NULL,
                cleaning_status TEXT NOT NULL,
                cleaning_report_json TEXT,
                mapped_schema_json TEXT,
                date_min TEXT,
                date_max TEXT,
                total_revenue REAL DEFAULT 0.0,
                is_active INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                invoice_no TEXT,
                stock_code TEXT,
                description TEXT,
                quantity REAL,
                invoice_date TEXT,
                unit_price REAL,
                customer_id TEXT,
                country TEXT,
                revenue REAL,
                is_cleaned INTEGER DEFAULT 1,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_transactions_dataset
                ON transactions(dataset_id);
            CREATE INDEX IF NOT EXISTS idx_transactions_country
                ON transactions(dataset_id, country);
            CREATE INDEX IF NOT EXISTS idx_transactions_date
                ON transactions(dataset_id, invoice_date);
            CREATE INDEX IF NOT EXISTS idx_transactions_customer
                ON transactions(dataset_id, customer_id);
            """
        )
        # Safe schema migration for existing SQLite databases
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(datasets);").fetchall()}
        if "mapped_schema_json" not in cols:
            conn.execute("ALTER TABLE datasets ADD COLUMN mapped_schema_json TEXT;")


def _prepare_transaction_records(
    df: pd.DataFrame,
    dataset_id: int,
    is_cleaned: int = 1,
) -> list[tuple[Any, ...]]:
    """Convert a dataframe into tuples aligned with the ``transactions`` table schema."""
    working = df.copy()
    if "Revenue" not in working.columns and {"Quantity", "UnitPrice"}.issubset(working.columns):
        qty = pd.to_numeric(working["Quantity"], errors="coerce")
        price = pd.to_numeric(working["UnitPrice"], errors="coerce")
        working["Revenue"] = (qty * price).round(4)

    def _col_or_none(col_name: str) -> pd.Series:
        if col_name in working.columns:
            return working[col_name]
        return pd.Series([None] * len(working), index=working.index)

    invoice_no = _col_or_none("InvoiceNo").where(lambda s: s.notna(), None)
    stock_code = _col_or_none("StockCode").where(lambda s: s.notna(), None)
    description = _col_or_none("Description").where(lambda s: s.notna(), None)
    quantity = pd.to_numeric(_col_or_none("Quantity"), errors="coerce")
    unit_price = pd.to_numeric(_col_or_none("UnitPrice"), errors="coerce")
    revenue = pd.to_numeric(_col_or_none("Revenue"), errors="coerce")
    customer_id = _col_or_none("CustomerID").where(lambda s: s.notna(), None)
    country = _col_or_none("Country").where(lambda s: s.notna(), None)

    if "InvoiceDate" in working.columns:
        parsed_dates = pd.to_datetime(working["InvoiceDate"], errors="coerce")
        invoice_date = parsed_dates.dt.strftime("%Y-%m-%d %H:%M:%S").where(parsed_dates.notna(), None)
    else:
        invoice_date = pd.Series([None] * len(working), index=working.index)

    def _clean_val(val: Any) -> Any:
        if pd.isna(val):
            return None
        if hasattr(val, "item"):
            return val.item()
        return str(val) if not isinstance(val, (int, float)) else val

    records = []
    for inv, code, desc, qty, dt_str, price, cust, ctry, rev in zip(
        invoice_no,
        stock_code,
        description,
        quantity,
        invoice_date,
        unit_price,
        customer_id,
        country,
        revenue,
    ):
        records.append(
            (
                dataset_id,
                _clean_val(inv),
                _clean_val(code),
                _clean_val(desc),
                None if pd.isna(qty) else float(qty),
                _clean_val(dt_str),
                None if pd.isna(price) else float(price),
                _clean_val(cust),
                _clean_val(ctry),
                None if pd.isna(rev) else float(rev),
                int(is_cleaned),
            )
        )
    return records


def _extract_date_bounds_and_revenue(df: pd.DataFrame) -> tuple[str | None, str | None, float]:
    """Compute date bounds and total revenue for dataset registry metadata."""
    date_min: str | None = None
    date_max: str | None = None
    if "InvoiceDate" in df.columns and not df.empty:
        parsed = pd.to_datetime(df["InvoiceDate"], errors="coerce").dropna()
        if not parsed.empty:
            date_min = parsed.min().strftime("%Y-%m-%d")
            date_max = parsed.max().strftime("%Y-%m-%d")

    total_rev = 0.0
    if not df.empty:
        if "Revenue" in df.columns:
            total_rev = float(pd.to_numeric(df["Revenue"], errors="coerce").fillna(0.0).sum())
        elif {"Quantity", "UnitPrice"}.issubset(df.columns):
            qty = pd.to_numeric(df["Quantity"], errors="coerce").fillna(0.0)
            price = pd.to_numeric(df["UnitPrice"], errors="coerce").fillna(0.0)
            total_rev = float((qty * price).sum())
    return date_min, date_max, round(total_rev, 2)


def _insert_transactions_chunked(
    conn: sqlite3.Connection,
    records: list[tuple[Any, ...]],
    chunk_size: int = 10000,
) -> None:
    """Insert transaction tuples in chunks for optimal SQLite throughput."""
    sql = """
        INSERT INTO transactions (
            dataset_id, invoice_no, stock_code, description,
            quantity, invoice_date, unit_price, customer_id,
            country, revenue, is_cleaned
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    for start in range(0, len(records), chunk_size):
        conn.executemany(sql, records[start : start + chunk_size])


def save_dataset(
    name: str,
    file_name: str,
    file_format: str,
    df: pd.DataFrame,
    raw_rows: int,
    cleaning_status: str = "Cleaned",
    cleaning_report: dict[str, Any] | None = None,
    set_active: bool = True,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> int:
    """Persist a dataset and its transactions into SQLite, returning the new dataset ID."""
    init_db(db_path)
    uploaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    date_min, date_max, total_rev = _extract_date_bounds_and_revenue(df)
    report_json = json.dumps(cleaning_report) if cleaning_report is not None else None
    canonical_present = [col for col in _DB_TO_CANONICAL.values() if col in df.columns]
    if "Revenue" not in canonical_present and {"Quantity", "UnitPrice"}.issubset(df.columns):
        canonical_present.append("Revenue")
    mapped_schema_json = json.dumps(canonical_present)
    is_cleaned_flag = 1 if cleaning_status.lower() == "cleaned" else 0

    with get_connection(db_path) as conn:
        if set_active:
            conn.execute("UPDATE datasets SET is_active = 0;")

        cursor = conn.execute(
            """
            INSERT INTO datasets (
                name, file_name, file_format, uploaded_at, raw_rows,
                cleaned_rows, cleaning_status, cleaning_report_json,
                mapped_schema_json, date_min, date_max, total_revenue, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name.strip() or file_name,
                file_name,
                file_format.upper(),
                uploaded_at,
                int(raw_rows),
                int(len(df)),
                cleaning_status,
                report_json,
                mapped_schema_json,
                date_min,
                date_max,
                total_rev,
                1 if set_active else 0,
            ),
        )
        dataset_id = int(cursor.lastrowid)
        records = _prepare_transaction_records(df, dataset_id=dataset_id, is_cleaned=is_cleaned_flag)
        _insert_transactions_chunked(conn, records)

    logger.info("Saved dataset id=%d ('%s', %d rows) to %s", dataset_id, name, len(df), db_path)
    return dataset_id


def update_dataset_cleaning(
    dataset_id: int,
    cleaned_df: pd.DataFrame,
    cleaning_report: dict[str, Any] | None = None,
    cleaning_status: str = "Cleaned",
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    """Replace stored transactions for an existing dataset with its cleaned version."""
    init_db(db_path)
    date_min, date_max, total_rev = _extract_date_bounds_and_revenue(cleaned_df)
    report_json = json.dumps(cleaning_report) if cleaning_report is not None else None
    canonical_present = [col for col in _DB_TO_CANONICAL.values() if col in cleaned_df.columns]
    if "Revenue" not in canonical_present and {"Quantity", "UnitPrice"}.issubset(cleaned_df.columns):
        canonical_present.append("Revenue")
    mapped_schema_json = json.dumps(canonical_present)

    with get_connection(db_path) as conn:
        exists = conn.execute("SELECT id FROM datasets WHERE id = ?;", (dataset_id,)).fetchone()
        if exists is None:
            raise DatabaseError(f"Dataset ID {dataset_id} does not exist.")

        conn.execute("DELETE FROM transactions WHERE dataset_id = ?;", (dataset_id,))
        records = _prepare_transaction_records(cleaned_df, dataset_id=dataset_id, is_cleaned=1)
        _insert_transactions_chunked(conn, records)

        conn.execute(
            """
            UPDATE datasets
            SET cleaned_rows = ?,
                cleaning_status = ?,
                cleaning_report_json = ?,
                mapped_schema_json = ?,
                date_min = ?,
                date_max = ?,
                total_revenue = ?
            WHERE id = ?;
            """,
            (
                int(len(cleaned_df)),
                cleaning_status,
                report_json,
                mapped_schema_json,
                date_min,
                date_max,
                total_rev,
                dataset_id,
            ),
        )
    logger.info("Updated dataset id=%d with %d cleaned rows", dataset_id, len(cleaned_df))


def list_datasets(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    """Return metadata for all persisted datasets ordered by newest first."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, name, file_name, file_format, uploaded_at, raw_rows,
                   cleaned_rows, cleaning_status, cleaning_report_json,
                   mapped_schema_json, date_min, date_max, total_revenue, is_active
            FROM datasets
            ORDER BY id DESC;
            """
        ).fetchall()
    return [dict(row) for row in rows]


def set_active_dataset(dataset_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Set the specified dataset as the active dataset."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        exists = conn.execute("SELECT id FROM datasets WHERE id = ?;", (dataset_id,)).fetchone()
        if exists is None:
            raise DatabaseError(f"Dataset ID {dataset_id} does not exist.")
        conn.execute("UPDATE datasets SET is_active = 0;")
        conn.execute("UPDATE datasets SET is_active = 1 WHERE id = ?;", (dataset_id,))


def load_dataset_transactions(
    dataset_id: int,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> pd.DataFrame:
    """Load transactions for a dataset ID into a canonical RetailLens dataframe."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        meta_row = conn.execute(
            "SELECT mapped_schema_json FROM datasets WHERE id = ?;",
            (dataset_id,),
        ).fetchone()
        df = pd.read_sql_query(
            """
            SELECT invoice_no, stock_code, description, quantity,
                   invoice_date, unit_price, customer_id, country, revenue
            FROM transactions
            WHERE dataset_id = ?
            ORDER BY id ASC;
            """,
            conn,
            params=(dataset_id,),
        )

    df = df.rename(columns=_DB_TO_CANONICAL)
    if meta_row and meta_row["mapped_schema_json"]:
        try:
            allowed_cols = set(json.loads(meta_row["mapped_schema_json"]))
            cols_to_keep = [c for c in df.columns if c in allowed_cols]
            if cols_to_keep:
                df = df[cols_to_keep].copy()
        except json.JSONDecodeError:
            pass
    elif not df.empty:
        # Legacy fallback: drop optional columns that are 100% null
        non_empty_cols = [c for c in df.columns if c == "Revenue" or df[c].notna().any()]
        df = df[non_empty_cols].copy()

    if "InvoiceDate" in df.columns:
        df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"], errors="coerce")
    return df


def get_active_dataset(
    db_path: Path | str = DEFAULT_DB_PATH,
) -> tuple[dict[str, Any] | None, pd.DataFrame]:
    """Return the active dataset metadata and transactions, or fallback to latest dataset."""
    datasets = list_datasets(db_path)
    if not datasets:
        return None, pd.DataFrame()

    active = next((d for d in datasets if d.get("is_active") == 1), datasets[0])
    df = load_dataset_transactions(int(active["id"]), db_path=db_path)
    return active, df


def delete_dataset(dataset_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Delete a dataset and its transactions; promote another dataset if active."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT is_active FROM datasets WHERE id = ?;", (dataset_id,)).fetchone()
        if row is None:
            raise DatabaseError(f"Dataset ID {dataset_id} does not exist.")
        was_active = int(row["is_active"]) == 1
        conn.execute("DELETE FROM datasets WHERE id = ?;", (dataset_id,))
        if was_active:
            latest = conn.execute("SELECT id FROM datasets ORDER BY id DESC LIMIT 1;").fetchone()
            if latest is not None:
                conn.execute("UPDATE datasets SET is_active = 1 WHERE id = ?;", (latest["id"],))


def _readonly_authorizer(
    action_code: int,
    arg1: str | None,
    arg2: str | None,
    db_name: str | None,
    trigger_name: str | None,
) -> int:
    """SQLite authorizer callback permitting read-only SELECT/PRAGMA/READ operations."""
    allowed_actions = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        sqlite3.SQLITE_PRAGMA,
    }
    if action_code in allowed_actions:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def execute_read_query(
    query: str,
    params: tuple[Any, ...] | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
    max_rows: int = 5000,
) -> pd.DataFrame:
    """Execute a read-only SQL query safely using SQLite's authorizer."""
    cleaned_sql = (query or "").strip()
    if not cleaned_sql:
        raise DatabaseError("SQL query cannot be empty.")

    init_db(db_path)
    resolved_path = Path(db_path)
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(resolved_path), timeout=15.0)
        conn.set_authorizer(_readonly_authorizer)
        df = pd.read_sql_query(cleaned_sql, conn, params=params)
        if len(df) > max_rows:
            df = df.head(max_rows)
        return df
    except (sqlite3.Error, pd.errors.DatabaseError, Exception) as exc:
        raise DatabaseError(f"SQL query failed: {exc}") from exc
    finally:
        if conn is not None:
            conn.close()


def get_sql_query_examples(dataset_id: int | None = None) -> dict[str, str]:
    """Return curated analytical SQL queries ready for the SQL Explorer."""
    ds_filter = f"dataset_id = {int(dataset_id)}" if dataset_id is not None else "dataset_id = (SELECT id FROM datasets WHERE is_active = 1 LIMIT 1)"
    return {
        "Monthly Revenue & Order Volume": f"""SELECT
    substr(invoice_date, 1, 7) AS sales_month,
    COUNT(DISTINCT invoice_no) AS total_orders,
    COUNT(DISTINCT customer_id) AS active_customers,
    ROUND(SUM(revenue), 2) AS total_revenue,
    ROUND(SUM(revenue) / NULLIF(COUNT(DISTINCT invoice_no), 0), 2) AS avg_order_value
FROM transactions
WHERE {ds_filter}
  AND invoice_date IS NOT NULL
GROUP BY sales_month
ORDER BY sales_month ASC;""",
        "Top 10 Products by Revenue": f"""SELECT
    COALESCE(stock_code, 'N/A') AS stock_code,
    COALESCE(description, 'Unspecified') AS product_description,
    SUM(quantity) AS total_units_sold,
    COUNT(DISTINCT invoice_no) AS order_count,
    ROUND(SUM(revenue), 2) AS total_revenue
FROM transactions
WHERE {ds_filter}
GROUP BY stock_code, product_description
ORDER BY total_revenue DESC
LIMIT 10;""",
        "Revenue Distribution by Country": f"""SELECT
    COALESCE(country, 'Unspecified') AS country,
    COUNT(DISTINCT invoice_no) AS total_orders,
    COUNT(DISTINCT customer_id) AS unique_customers,
    ROUND(SUM(revenue), 2) AS total_revenue,
    ROUND(
        100.0 * SUM(revenue) / NULLIF((SELECT SUM(revenue) FROM transactions WHERE {ds_filter}), 0),
        2
    ) AS revenue_share_pct
FROM transactions
WHERE {ds_filter}
GROUP BY country
ORDER BY total_revenue DESC
LIMIT 15;""",
        "Top 15 Customers by Spend": f"""SELECT
    customer_id,
    COUNT(DISTINCT invoice_no) AS order_count,
    SUM(quantity) AS total_units,
    ROUND(SUM(revenue), 2) AS total_spend,
    ROUND(SUM(revenue) / NULLIF(COUNT(DISTINCT invoice_no), 0), 2) AS avg_order_value,
    MIN(invoice_date) AS first_purchase,
    MAX(invoice_date) AS last_purchase
FROM transactions
WHERE {ds_filter}
  AND customer_id IS NOT NULL
  AND customer_id != 'Guest / Unregistered'
GROUP BY customer_id
ORDER BY total_spend DESC
LIMIT 15;""",
        "Registered Datasets Summary": """SELECT
    id,
    name,
    file_name,
    file_format,
    raw_rows,
    cleaned_rows,
    cleaning_status,
    date_min,
    date_max,
    ROUND(total_revenue, 2) AS total_revenue,
    is_active,
    uploaded_at
FROM datasets
ORDER BY id DESC;""",
    }
