"""Data ingestion, validation, column mapping integration, and profiling for RetailLens."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO

import pandas as pd

from src.column_mapper import ColumnMapper, MappingPlan, clean_numeric_series, normalize_column_name
from src.config import CANONICAL_COLUMNS, REQUIRED_COLUMNS, get_logger

logger = get_logger("retaillens.data_loader")


class DataLoadError(Exception):
    """Raised when an uploaded or local dataset file cannot be loaded or validated."""


@dataclass
class DatasetProfile:
    """Comprehensive diagnostic profile of a loaded dataset."""

    row_count: int
    column_count: int
    duplicate_rows: int
    memory_mb: float
    columns: list[str]
    dtypes: dict[str, str]
    missing_counts: dict[str, int]
    missing_percentages: dict[str, float]
    negative_quantity_rows: int = 0
    zero_quantity_rows: int = 0
    invalid_price_rows: int = 0
    invalid_revenue_rows: int = 0
    cancelled_invoice_rows: int = 0
    unparseable_date_rows: int = 0
    non_numeric_quantity_rows: int = 0
    non_numeric_price_rows: int = 0
    date_min: str | None = None
    date_max: str | None = None


@dataclass
class DatasetValidationResult:
    """Outcome of schema and data-type validation."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    column_mapping: dict[str, str] = field(default_factory=dict)
    missing_canonical_columns: list[str] = field(default_factory=list)
    capabilities: dict[str, bool] = field(default_factory=dict)


def _normalize_key(col_name: str) -> str:
    """Normalize a column header for alias matching."""
    return normalize_column_name(col_name)


def inspect_dataset_mapping(
    df: pd.DataFrame,
    custom_aliases: dict[str, str] | None = None,
) -> MappingPlan:
    """Analyze a raw dataframe and generate an intelligent column mapping plan."""
    cleaned_df = df.copy()
    cleaned_df.columns = [str(c).strip() for c in cleaned_df.columns]
    mapper = ColumnMapper(custom_aliases=custom_aliases)
    return mapper.suggest_mapping(cleaned_df)


def standardize_column_names(
    df: pd.DataFrame,
    custom_aliases: dict[str, str] | None = None,
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Strip whitespace and map recognized/fuzzy column names to canonical RetailLens fields.

    Returns a copy of the dataframe with standardized column names and a mapping
    dictionary of ``{original_name: standardized_name}`` for renamed columns.
    """
    cleaned_df = df.copy()
    cleaned_df.columns = [str(c).strip() for c in cleaned_df.columns]
    mapper = ColumnMapper(custom_aliases=custom_aliases)
    plan = mapper.suggest_mapping(cleaned_df)
    transformed = mapper.transform_dataframe(cleaned_df, plan.mapping)
    renamed_only = {src: dst for src, dst in plan.mapping.items() if src != dst}
    return transformed, renamed_only


def _detect_csv_delimiter(sample_bytes: bytes) -> str:
    """Detect common CSV delimiters from the header sample."""
    try:
        header_line = sample_bytes.decode("utf-8", errors="ignore").splitlines()[0]
    except IndexError:
        return ","

    candidates = [(",", header_line.count(",")), (";", header_line.count(";")), ("\t", header_line.count("\t"))]
    best_delim, best_count = max(candidates, key=lambda item: item[1])
    return best_delim if best_count > 0 else ","


def load_dataset_file(
    source: str | Path | BinaryIO | Any,
    file_name: str | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load a CSV or Excel (.xlsx) dataset with encoding fallback and basic file validation.

    Args:
        source: File path or file-like object (such as Streamlit's UploadedFile).
        file_name: Explicit file name used to determine extension when ``source`` is a stream.

    Returns:
        Tuple of ``(DataFrame, metadata_dict)``.

    Raises:
        DataLoadError: If the file format is unsupported, empty, or unreadable.
    """
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists() or not path.is_file():
            raise DataLoadError(f"File not found: {path}")
        resolved_name = file_name or path.name
        raw_bytes = path.read_bytes()
    else:
        resolved_name = file_name or getattr(source, "name", "uploaded_dataset")
        if hasattr(source, "seek"):
            source.seek(0)
        raw_bytes = source.read()
        if hasattr(source, "seek"):
            source.seek(0)

    if not raw_bytes:
        raise DataLoadError(f"The file '{resolved_name}' is empty (0 bytes).")

    ext = Path(resolved_name).suffix.lower()
    if ext not in {".csv", ".xlsx"}:
        raise DataLoadError(
            f"Unsupported file format '{ext or 'unknown'}'. Please upload a .csv or .xlsx file."
        )

    metadata: dict[str, Any] = {
        "file_name": resolved_name,
        "file_format": ext.lstrip(".").upper(),
        "file_size_bytes": len(raw_bytes),
        "encoding": None,
        "delimiter": None,
    }

    if ext == ".csv":
        delimiter = _detect_csv_delimiter(raw_bytes[:8192])
        metadata["delimiter"] = delimiter
        encodings = ("utf-8", "utf-8-sig", "latin1", "cp1252")
        last_error: Exception | None = None
        df: pd.DataFrame | None = None

        for encoding in encodings:
            try:
                buffer = io.BytesIO(raw_bytes)
                df = pd.read_csv(buffer, encoding=encoding, sep=delimiter, low_memory=False)
                metadata["encoding"] = encoding
                break
            except (UnicodeDecodeError, pd.errors.ParserError) as exc:
                last_error = exc
            except pd.errors.EmptyDataError as exc:
                raise DataLoadError(f"The CSV file '{resolved_name}' contains no data.") from exc

        if df is None:
            raise DataLoadError(
                f"Failed to parse CSV '{resolved_name}' with standard encodings: {last_error}"
            )
    else:
        try:
            buffer = io.BytesIO(raw_bytes)
            df = pd.read_excel(buffer, engine="openpyxl")
            metadata["encoding"] = "xlsx-openpyxl"
        except Exception as exc:
            raise DataLoadError(f"Failed to read Excel file '{resolved_name}': {exc}") from exc

    if df.empty or len(df.columns) == 0:
        raise DataLoadError(f"The dataset '{resolved_name}' contains no rows or columns.")

    # Normalize stripped header strings on load
    df.columns = [str(c).strip() for c in df.columns]

    logger.info(
        "Loaded file '%s' (%s): %d rows, %d columns",
        resolved_name,
        metadata["file_format"],
        len(df),
        len(df.columns),
    )
    return df, metadata


def apply_and_validate_mapping(
    df: pd.DataFrame,
    user_mapping: dict[str, str | None],
    custom_aliases: dict[str, str] | None = None,
    base_plan: MappingPlan | None = None,
) -> tuple[pd.DataFrame, MappingPlan, DatasetValidationResult]:
    """Apply an explicit user mapping ``{canonical: source_col}`` and validate the result."""
    cleaned_df = df.copy()
    cleaned_df.columns = [str(c).strip() for c in cleaned_df.columns]
    mapper = ColumnMapper(custom_aliases=custom_aliases)
    plan = mapper.apply_manual_mapping(cleaned_df, user_mapping=user_mapping, base_plan=base_plan)

    if not plan.is_valid:
        return cleaned_df, plan, DatasetValidationResult(
            is_valid=False,
            errors=plan.errors,
            warnings=plan.warnings,
            column_mapping={s: c for s, c in plan.mapping.items() if s != c},
            missing_canonical_columns=[c for c in CANONICAL_COLUMNS if c not in plan.mapping.values()],
            capabilities=plan.capabilities,
        )

    mapped_df = mapper.transform_dataframe(cleaned_df, plan.mapping)
    return validate_mapped_dataframe(mapped_df, plan)


def validate_mapped_dataframe(
    mapped_df: pd.DataFrame,
    plan: MappingPlan,
) -> tuple[pd.DataFrame, MappingPlan, DatasetValidationResult]:
    """Run full-column validation on an already mapped dataframe."""
    errors: list[str] = list(plan.errors)
    warnings: list[str] = list(plan.warnings)

    if len(mapped_df) == 0:
        if "Dataset contains 0 rows." not in errors:
            errors.append("Dataset contains 0 rows.")

    for num_col in ("Quantity", "UnitPrice", "Revenue"):
        if num_col in mapped_df.columns:
            coerced = clean_numeric_series(mapped_df[num_col])
            valid_count = int(coerced.notna().sum())
            non_null_count = int(mapped_df[num_col].dropna().shape[0])
            if valid_count == 0:
                msg = f"Column '{num_col}' does not contain any valid numeric values."
                if msg not in errors:
                    errors.append(msg)
            elif valid_count < non_null_count:
                non_numeric = non_null_count - valid_count
                warnings.append(
                    f"Column '{num_col}' contains {non_numeric:,} non-numeric value(s) that will be flagged during cleaning."
                )

    if "InvoiceDate" in mapped_df.columns:
        parsed_dates = pd.to_datetime(mapped_df["InvoiceDate"], errors="coerce")
        valid_dates = int(parsed_dates.notna().sum())
        non_null_dates = int(mapped_df["InvoiceDate"].dropna().shape[0])
        if valid_dates == 0 and non_null_dates > 0:
            warnings.append(
                "Column 'InvoiceDate' could not be parsed as valid dates. Time-series features may be unavailable."
            )
        elif valid_dates < non_null_dates:
            bad_dates = non_null_dates - valid_dates
            warnings.append(f"Column 'InvoiceDate' has {bad_dates:,} unparseable date value(s).")

    missing_canonical = [col for col in CANONICAL_COLUMNS if col not in mapped_df.columns]
    renamed_only = {src: dst for src, dst in plan.mapping.items() if src != dst}

    return (
        mapped_df,
        plan,
        DatasetValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            column_mapping=renamed_only,
            missing_canonical_columns=missing_canonical,
            capabilities=plan.capabilities,
        ),
    )


def validate_dataset(
    df: pd.DataFrame,
    custom_aliases: dict[str, str] | None = None,
) -> tuple[pd.DataFrame, DatasetValidationResult]:
    """Auto-map column names and validate schema, numeric fields, and dates.

    Returns ``(standardized_df, DatasetValidationResult)``.
    """
    cleaned_df = df.copy()
    cleaned_df.columns = [str(c).strip() for c in cleaned_df.columns]
    mapper = ColumnMapper(custom_aliases=custom_aliases)
    plan = mapper.suggest_mapping(cleaned_df)
    mapped_df = mapper.transform_dataframe(cleaned_df, plan.mapping)
    final_df, _, result = validate_mapped_dataframe(mapped_df, plan)
    return final_df, result


def profile_dataframe(df: pd.DataFrame) -> DatasetProfile:
    """Compute data-quality metrics and structural diagnostics for a dataframe."""
    row_count = int(len(df))
    col_count = int(len(df.columns))
    duplicate_rows = int(df.duplicated().sum())
    memory_mb = float(df.memory_usage(deep=True).sum() / (1024 * 1024))

    missing_counts = {str(col): int(df[col].isna().sum()) for col in df.columns}
    missing_percentages = {
        str(col): round((count / row_count) * 100.0, 2) if row_count > 0 else 0.0
        for col, count in missing_counts.items()
    }
    dtypes = {str(col): str(df[col].dtype) for col in df.columns}

    neg_qty = 0
    zero_qty = 0
    non_num_qty = 0
    if "Quantity" in df.columns:
        qty_num = clean_numeric_series(df["Quantity"])
        non_num_qty = int(df["Quantity"].notna().sum() - qty_num.notna().sum())
        neg_qty = int((qty_num < 0).sum())
        zero_qty = int((qty_num == 0).sum())

    invalid_price = 0
    non_num_price = 0
    if "UnitPrice" in df.columns:
        price_num = clean_numeric_series(df["UnitPrice"])
        non_num_price = int(df["UnitPrice"].notna().sum() - price_num.notna().sum())
        invalid_price = int((price_num <= 0).sum())

    invalid_revenue = 0
    if "Revenue" in df.columns:
        rev_num = clean_numeric_series(df["Revenue"])
        invalid_revenue = int((rev_num <= 0).sum())

    cancelled_invoices = 0
    if "InvoiceNo" in df.columns:
        inv_str = df["InvoiceNo"].astype(str).str.strip()
        cancelled_invoices = int(inv_str.str.upper().str.startswith("C").sum())

    unparseable_dates = 0
    date_min: str | None = None
    date_max: str | None = None
    if "InvoiceDate" in df.columns:
        parsed = pd.to_datetime(df["InvoiceDate"], errors="coerce")
        unparseable_dates = int(df["InvoiceDate"].notna().sum() - parsed.notna().sum())
        valid_parsed = parsed.dropna()
        if not valid_parsed.empty:
            date_min = valid_parsed.min().strftime("%Y-%m-%d")
            date_max = valid_parsed.max().strftime("%Y-%m-%d")

    return DatasetProfile(
        row_count=row_count,
        column_count=col_count,
        duplicate_rows=duplicate_rows,
        memory_mb=round(memory_mb, 2),
        columns=[str(c) for c in df.columns],
        dtypes=dtypes,
        missing_counts=missing_counts,
        missing_percentages=missing_percentages,
        negative_quantity_rows=neg_qty,
        zero_quantity_rows=zero_qty,
        invalid_price_rows=invalid_price,
        invalid_revenue_rows=invalid_revenue,
        cancelled_invoice_rows=cancelled_invoices,
        unparseable_date_rows=unparseable_dates,
        non_numeric_quantity_rows=non_num_qty,
        non_numeric_price_rows=non_num_price,
        date_min=date_min,
        date_max=date_max,
    )
