"""Intelligent Column Mapping Engine for RetailLens.

Provides automatic column normalization, configurable alias matching, fuzzy
similarity scoring, semantic data-type detection, confidence scoring, ambiguity
detection, and manual mapping validation for diverse retail sales schemas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

import numpy as np
import pandas as pd

from src.config import ALL_MAPPABLE_COLUMNS, CANONICAL_FIELDS, DEFAULT_FIELD_ALIASES, get_logger

logger = get_logger("retaillens.column_mapper")

_CURRENCY_CLEAN_RE = re.compile(r"[,$£€¥\s]")
_DATE_HINT_RE = re.compile(r"[-/:]|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec", re.IGNORECASE)
_EXCLUDED_REVENUE_PRICE_TOKENS = {"cost", "cogs", "profit", "margin", "tax", "vat", "discount", "shipping", "freight"}


@dataclass
class ColumnTypeProfile:
    """Detected semantic and structural profile for a single source column."""

    column_name: str
    normalized_name: str
    pandas_dtype: str
    detected_type: str
    non_null_count: int
    null_pct: float
    unique_count: int
    sample_values: list[str] = field(default_factory=list)
    numeric_parse_rate: float = 0.0
    date_parse_rate: float = 0.0


@dataclass
class MappingSuggestion:
    """Mapping suggestion and confidence diagnostics for one canonical RetailLens field."""

    canonical_field: str
    source_column: str | None
    confidence: float
    match_method: str  # exact | alias | fuzzy | manual | unmapped
    detected_type: str | None = None
    type_compatible: bool = True
    is_ambiguous: bool = False
    competing_candidates: list[tuple[str, float]] = field(default_factory=list)
    notes: str = ""


@dataclass
class MappingPlan:
    """Complete schema mapping plan, validation status, and enabled capabilities."""

    suggestions: dict[str, MappingSuggestion]
    source_profiles: dict[str, ColumnTypeProfile]
    mapping: dict[str, str]  # {source_column: canonical_field}
    unmapped_source_columns: list[str] = field(default_factory=list)
    ambiguous_fields: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    is_valid: bool = True
    capabilities: dict[str, bool] = field(default_factory=dict)


def normalize_column_name(name: str) -> str:
    """Normalize arbitrary column headers to lowercase snake_case tokens.

    Examples:
        ``"OrderDate"`` -> ``"order_date"``
        ``"Unit Price (£)"`` -> ``"unit_price"``
        ``"cust-ID"`` -> ``"cust_id"``
    """
    text = str(name).strip()
    # Split camelCase / PascalCase boundaries (e.g., OrderDate -> Order_Date, custID -> cust_ID)
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text)
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", text)
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def clean_numeric_series(series: pd.Series) -> pd.Series:
    """Coerce numeric or currency-formatted strings (e.g. ``'$1,250.50'``) to float."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    cleaned = (
        series.astype(str)
        .str.strip()
        .str.replace(_CURRENCY_CLEAN_RE, "", regex=True)
        .replace({"": np.nan, "nan": np.nan, "None": np.nan, "NULL": np.nan, "null": np.nan})
    )
    return pd.to_numeric(cleaned, errors="coerce")


def detect_column_type(series: pd.Series, col_name: str, sample_size: int = 500) -> ColumnTypeProfile:
    """Infer semantic data type, parseability rates, and sample values for a column."""
    total_rows = len(series)
    non_null = series.dropna()
    non_null_count = int(len(non_null))
    null_pct = round(((total_rows - non_null_count) / total_rows) * 100.0, 2) if total_rows > 0 else 0.0
    unique_count = int(non_null.nunique()) if non_null_count > 0 else 0
    norm_name = normalize_column_name(col_name)

    if non_null_count == 0:
        return ColumnTypeProfile(
            column_name=str(col_name),
            normalized_name=norm_name,
            pandas_dtype=str(series.dtype),
            detected_type="empty",
            non_null_count=0,
            null_pct=100.0,
            unique_count=0,
            sample_values=[],
            numeric_parse_rate=0.0,
            date_parse_rate=0.0,
        )

    sample = non_null.head(sample_size)
    sample_values = [str(v)[:40] for v in sample.head(4).tolist()]

    if pd.api.types.is_datetime64_any_dtype(series):
        return ColumnTypeProfile(
            column_name=str(col_name),
            normalized_name=norm_name,
            pandas_dtype=str(series.dtype),
            detected_type="datetime",
            non_null_count=non_null_count,
            null_pct=null_pct,
            unique_count=unique_count,
            sample_values=sample_values,
            numeric_parse_rate=0.0,
            date_parse_rate=1.0,
        )

    if pd.api.types.is_bool_dtype(series):
        return ColumnTypeProfile(
            column_name=str(col_name),
            normalized_name=norm_name,
            pandas_dtype=str(series.dtype),
            detected_type="categorical",
            non_null_count=non_null_count,
            null_pct=null_pct,
            unique_count=unique_count,
            sample_values=sample_values,
            numeric_parse_rate=0.0,
            date_parse_rate=0.0,
        )

    if pd.api.types.is_numeric_dtype(series):
        num_vals = pd.to_numeric(sample, errors="coerce")
        finite_rate = float(np.isfinite(num_vals.dropna()).mean()) if not num_vals.dropna().empty else 0.0
        is_int_like = pd.api.types.is_integer_dtype(series) or bool(
            (num_vals.dropna() % 1 == 0).all() if not num_vals.dropna().empty else False
        )
        # Integer columns with high uniqueness and ID-like header hint look like identifiers
        if is_int_like and any(tok in norm_name for tok in ("id", "code", "no", "num", "sku", "key")):
            detected = "identifier"
        else:
            detected = "numeric"
        return ColumnTypeProfile(
            column_name=str(col_name),
            normalized_name=norm_name,
            pandas_dtype=str(series.dtype),
            detected_type=detected,
            non_null_count=non_null_count,
            null_pct=null_pct,
            unique_count=unique_count,
            sample_values=sample_values,
            numeric_parse_rate=round(finite_rate, 3),
            date_parse_rate=0.0,
        )

    # String / mixed object inspection
    sample_str = sample.astype(str).str.strip()
    num_parsed = clean_numeric_series(sample_str)
    num_rate = float(num_parsed.notna().mean()) if len(sample_str) > 0 else 0.0

    # Only test datetime parsing on values that contain date-like hints (never plain numbers)
    hint_mask = sample_str.str.contains(_DATE_HINT_RE, regex=True, na=False)
    date_rate = 0.0
    if hint_mask.mean() >= 0.5:
        parsed_dt = pd.to_datetime(sample_str.loc[hint_mask], errors="coerce")
        date_rate = float((parsed_dt.notna().sum()) / len(sample_str))

    if date_rate >= 0.70 and date_rate >= num_rate:
        detected = "datetime"
    elif num_rate >= 0.75:
        detected = "numeric"
    else:
        uniqueness_ratio = unique_count / max(non_null_count, 1)
        avg_len = float(sample_str.str.len().mean())
        has_spaces = float(sample_str.str.contains(r"\s", regex=True).mean())
        if any(tok in norm_name for tok in ("id", "code", "sku", "invoice", "order")) and has_spaces < 0.2:
            detected = "identifier"
        elif uniqueness_ratio <= 0.25 and avg_len <= 28:
            detected = "categorical"
        elif has_spaces < 0.1 and avg_len <= 20 and uniqueness_ratio > 0.3:
            detected = "identifier"
        else:
            detected = "text"

    return ColumnTypeProfile(
        column_name=str(col_name),
        normalized_name=norm_name,
        pandas_dtype=str(series.dtype),
        detected_type=detected,
        non_null_count=non_null_count,
        null_pct=null_pct,
        unique_count=unique_count,
        sample_values=sample_values,
        numeric_parse_rate=round(num_rate, 3),
        date_parse_rate=round(date_rate, 3),
    )


def parse_custom_aliases_text(text: str) -> dict[str, str]:
    """Parse user-defined ``source_alias = CanonicalField`` lines into a dictionary."""
    overrides: dict[str, str] = {}
    for line in (text or "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        left, right = stripped.split("=", 1)
        alias_norm = normalize_column_name(left)
        canonical_target = right.strip()
        if alias_norm and canonical_target in CANONICAL_FIELDS:
            overrides[alias_norm] = canonical_target
    return overrides


def compute_mapping_capabilities(mapped_canonical_fields: set[str] | list[str]) -> dict[str, bool]:
    """Determine which analytics views and KPIs are supported by mapped canonical fields."""
    fields = set(mapped_canonical_fields)
    has_revenue = ("Revenue" in fields) or ({"Quantity", "UnitPrice"}.issubset(fields))
    has_orders = "InvoiceNo" in fields
    has_dates = "InvoiceDate" in fields
    has_products = ("Description" in fields) or ("StockCode" in fields)
    has_customers = "CustomerID" in fields
    has_countries = "Country" in fields

    return {
        "revenue": has_revenue,
        "quantity": "Quantity" in fields,
        "unit_price": "UnitPrice" in fields,
        "orders": has_orders,
        "dates": has_dates,
        "products": has_products,
        "customers": has_customers,
        "countries": has_countries,
        "rfm_segmentation": has_revenue and has_customers and has_dates,
        "repeat_analysis": has_revenue and has_customers and has_orders,
    }


def _check_type_compatibility(canonical_field: str, profile: ColumnTypeProfile) -> tuple[bool, float, str]:
    """Check whether a source column's detected data type fits a canonical field."""
    expected = CANONICAL_FIELDS[canonical_field]["expected_type"]
    if profile.detected_type == "empty":
        return True, 0.0, "Column is completely empty"

    if expected == "numeric":
        if profile.numeric_parse_rate >= 0.70:
            return True, 0.04, ""
        if profile.numeric_parse_rate > 0.0:
            return False, -0.20, f"Only {profile.numeric_parse_rate * 100:.0f}% numeric values"
        return False, -0.45, f"Detected type '{profile.detected_type}' is not numeric"

    if expected == "datetime":
        if profile.detected_type == "datetime" or profile.date_parse_rate >= 0.70:
            return True, 0.05, ""
        if profile.date_parse_rate > 0.0:
            return False, -0.20, f"Only {profile.date_parse_rate * 100:.0f}% parseable dates"
        return False, -0.45, f"Detected type '{profile.detected_type}' is not a valid date"

    if expected == "categorical":
        if profile.detected_type in {"categorical", "text", "identifier"}:
            return True, 0.02, ""
        return False, -0.25, f"Numeric column unexpected for {canonical_field}"

    if expected == "text":
        if profile.detected_type in {"text", "categorical", "identifier"}:
            return True, 0.02, ""
        return False, -0.25, f"Numeric column unexpected for {canonical_field}"

    # Identifier (InvoiceNo, StockCode, CustomerID)
    if profile.detected_type in {"identifier", "numeric", "text", "categorical"}:
        if profile.detected_type == "datetime":
            return False, -0.35, "Datetime column unexpected for identifier"
        return True, 0.02, ""
    return True, 0.0, ""


class ColumnMapper:
    """Intelligent column mapper supporting normalization, aliases, fuzzy matching, and validation."""

    def __init__(
        self,
        field_aliases: dict[str, list[str]] | None = None,
        custom_aliases: dict[str, str] | None = None,
        fuzzy_threshold: float = 0.62,
    ) -> None:
        self.fuzzy_threshold = fuzzy_threshold
        self.field_aliases: dict[str, list[str]] = {
            field: list(aliases)
            for field, aliases in (field_aliases or DEFAULT_FIELD_ALIASES).items()
        }
        self.custom_aliases: dict[str, str] = {}
        if custom_aliases:
            for alias, canonical in custom_aliases.items():
                if canonical in CANONICAL_FIELDS:
                    norm_alias = normalize_column_name(alias)
                    self.custom_aliases[norm_alias] = canonical
                    if norm_alias not in self.field_aliases[canonical]:
                        self.field_aliases[canonical].insert(0, norm_alias)

        # Normalized lookup map: normalized_alias -> (canonical_field, is_canonical_name)
        self._normalized_lookup: dict[str, tuple[str, bool]] = {}
        for canonical in ALL_MAPPABLE_COLUMNS:
            canon_norm = normalize_column_name(canonical)
            self._normalized_lookup[canon_norm] = (canonical, True)
            self._normalized_lookup[canon_norm.replace("_", "")] = (canonical, True)
            for alias in self.field_aliases.get(canonical, []):
                alias_norm = normalize_column_name(alias)
                self._normalized_lookup.setdefault(alias_norm, (canonical, False))
                self._normalized_lookup.setdefault(alias_norm.replace("_", ""), (canonical, False))

    def _score_pair(
        self,
        profile: ColumnTypeProfile,
        canonical_field: str,
    ) -> tuple[float, str, bool, str]:
        """Compute match confidence (0..1), method, type compatibility, and note for a pair."""
        norm_src = profile.normalized_name
        flat_src = norm_src.replace("_", "")
        src_tokens = set(norm_src.split("_")) if norm_src else set()

        # Guard against mapping cost/profit/margin/tax columns automatically to selling price/revenue
        if canonical_field in {"UnitPrice", "Revenue"} and (src_tokens & _EXCLUDED_REVENUE_PRICE_TOKENS):
            if norm_src not in {normalize_column_name(a) for a in self.field_aliases[canonical_field]}:
                return 0.0, "unmapped", False, "Excluded financial metric (cost/profit/margin/tax)"

        # 1. Custom alias override
        if norm_src in self.custom_aliases and self.custom_aliases[norm_src] == canonical_field:
            compatible, adj, note = _check_type_compatibility(canonical_field, profile)
            score = round(min(1.0, max(0.0, 0.96 + adj)), 3)
            return score, "alias", compatible, note or "Matched custom alias rule"

        # 2. Exact canonical match
        canon_norm = normalize_column_name(canonical_field)
        if profile.column_name == canonical_field or norm_src == canon_norm or flat_src == canon_norm.replace("_", ""):
            compatible, adj, note = _check_type_compatibility(canonical_field, profile)
            if profile.column_name == canonical_field and compatible:
                return 1.0, "exact", True, "Exact canonical column match"
            score = round(min(1.0, max(0.0, 0.96 + (adj if adj < 0 else 0.04))), 3)
            return score, "exact", compatible, note or "Exact normalized canonical match"

        # 3. Alias dictionary match
        alias_norms = [normalize_column_name(a) for a in self.field_aliases.get(canonical_field, [])]
        alias_flats = {a.replace("_", "") for a in alias_norms}
        if norm_src in alias_norms or flat_src in alias_flats:
            compatible, adj, note = _check_type_compatibility(canonical_field, profile)
            score = round(min(0.98, max(0.0, 0.91 + adj)), 3)
            return score, "alias", compatible, note or "Matched alias dictionary"

        # 4. Fuzzy & token similarity against canonical name and field aliases
        best_sim = 0.0
        best_ref = canon_norm
        candidates_to_compare = [canon_norm] + alias_norms
        for ref in candidates_to_compare:
            seq_ratio = SequenceMatcher(None, norm_src, ref).ratio()
            flat_ratio = SequenceMatcher(None, flat_src, ref.replace("_", "")).ratio()
            ref_tokens = set(ref.split("_")) if ref else set()
            if src_tokens and ref_tokens:
                overlap = len(src_tokens & ref_tokens) / len(src_tokens | ref_tokens)
                # Boost when a strong domain token matches (e.g. 'qty' in 'qty_ordered')
                subset_bonus = 0.12 if (ref_tokens.issubset(src_tokens) or src_tokens.issubset(ref_tokens)) else 0.0
                token_score = min(1.0, overlap + subset_bonus)
            else:
                token_score = 0.0
            combined = max(seq_ratio, flat_ratio, 0.55 * max(seq_ratio, flat_ratio) + 0.45 * token_score)
            if combined > best_sim:
                best_sim = combined
                best_ref = ref

        if best_sim < 0.56:
            return 0.0, "unmapped", True, ""

        compatible, adj, note = _check_type_compatibility(canonical_field, profile)
        # Scale fuzzy score into [0.0, 0.89]
        raw_fuzzy = min(0.89, best_sim * 0.89)
        final_score = round(max(0.0, min(0.89, raw_fuzzy + adj)), 3)
        if final_score < self.fuzzy_threshold:
            return 0.0, "unmapped", compatible, note

        fuzzy_note = note or f"Fuzzy similarity to '{best_ref}' ({best_sim * 100:.0f}%)"
        return final_score, "fuzzy", compatible, fuzzy_note

    def suggest_mapping(self, df: pd.DataFrame) -> MappingPlan:
        """Analyze dataframe columns and propose optimal 1-to-1 canonical mappings."""
        source_cols = [str(c) for c in df.columns]
        source_profiles = {col: detect_column_type(df[col], col) for col in source_cols}

        # Build score matrix
        pair_details: dict[tuple[str, str], tuple[float, str, bool, str]] = {}
        for src in source_cols:
            prof = source_profiles[src]
            for canon in ALL_MAPPABLE_COLUMNS:
                score, method, compatible, note = self._score_pair(prof, canon)
                if score > 0.0:
                    pair_details[(src, canon)] = (score, method, compatible, note)

        # Greedy 1-to-1 assignment ordered by highest score, preferring exact/alias & required fields on ties
        ranked_pairs = sorted(
            pair_details.items(),
            key=lambda kv: (
                kv[1][0],
                1 if kv[1][1] == "exact" else (0.5 if kv[1][1] == "alias" else 0.0),
                1 if kv[0][1] in {"Quantity", "UnitPrice", "Revenue"} else 0,
            ),
            reverse=True,
        )

        assigned_sources: set[str] = set()
        assigned_canonicals: dict[str, tuple[str, float, str, bool, str]] = {}
        for (src, canon), detail in ranked_pairs:
            if src in assigned_sources or canon in assigned_canonicals:
                continue
            assigned_sources.add(src)
            assigned_canonicals[canon] = (src, *detail)

        suggestions: dict[str, MappingSuggestion] = {}
        ambiguous_fields: list[str] = []

        for canon in ALL_MAPPABLE_COLUMNS:
            # Collect all viable source candidates for this canonical field
            canon_candidates = sorted(
                [(src, pair_details[(src, canon)][0]) for src in source_cols if (src, canon) in pair_details],
                key=lambda item: item[1],
                reverse=True,
            )

            if canon in assigned_canonicals:
                src, score, method, compatible, note = assigned_canonicals[canon]
                # Ambiguity check 1: another source column competes closely for this canonical field
                competing = [(s, sc) for s, sc in canon_candidates if s != src and sc >= 0.60 and (score - sc) <= 0.10]
                # Ambiguity check 2: this source column also scored closely for a different canonical field
                other_canon_scores = [
                    (c, pair_details[(src, c)][0])
                    for c in ALL_MAPPABLE_COLUMNS
                    if c != canon and (src, c) in pair_details and (score - pair_details[(src, c)][0]) <= 0.08
                ]
                is_ambig = bool(competing or other_canon_scores)
                if is_ambig:
                    ambiguous_fields.append(canon)
                    if competing:
                        comp_str = ", ".join(f"'{s}' ({sc * 100:.0f}%)" for s, sc in competing[:2])
                        note = f"Ambiguous: competing candidate(s) {comp_str}"
                    elif other_canon_scores:
                        alt_str = ", ".join(f"{c} ({sc * 100:.0f}%)" for c, sc in other_canon_scores[:2])
                        note = f"Ambiguous: '{src}' also matches {alt_str}"

                suggestions[canon] = MappingSuggestion(
                    canonical_field=canon,
                    source_column=src,
                    confidence=score,
                    match_method=method,
                    detected_type=source_profiles[src].detected_type,
                    type_compatible=compatible,
                    is_ambiguous=is_ambig,
                    competing_candidates=canon_candidates[:4],
                    notes=note,
                )
            else:
                suggestions[canon] = MappingSuggestion(
                    canonical_field=canon,
                    source_column=None,
                    confidence=0.0,
                    match_method="unmapped",
                    detected_type=None,
                    type_compatible=True,
                    is_ambiguous=False,
                    competing_candidates=canon_candidates[:4],
                    notes="Not detected in dataset",
                )

        mapping = {
            sug.source_column: canon
            for canon, sug in suggestions.items()
            if sug.source_column is not None
        }
        return self._validate_plan(df, suggestions, source_profiles, mapping, ambiguous_fields)

    def apply_manual_mapping(
        self,
        df: pd.DataFrame,
        user_mapping: dict[str, str | None],
        base_plan: MappingPlan | None = None,
    ) -> MappingPlan:
        """Build and validate a MappingPlan from explicit user selections ``{canonical: source_col}``."""
        source_cols = [str(c) for c in df.columns]
        source_profiles = (
            base_plan.source_profiles
            if base_plan is not None
            else {col: detect_column_type(df[col], col) for col in source_cols}
        )

        suggestions: dict[str, MappingSuggestion] = {}
        mapping: dict[str, str] = {}
        errors: list[str] = []
        used_sources: dict[str, list[str]] = {}

        for canon in ALL_MAPPABLE_COLUMNS:
            chosen = user_mapping.get(canon)
            if chosen is not None and chosen != "" and chosen not in source_cols:
                errors.append(f"Selected source column '{chosen}' for '{canon}' does not exist in dataset.")
                chosen = None

            if chosen:
                used_sources.setdefault(chosen, []).append(canon)
                prof = source_profiles[chosen]
                compatible, _, type_note = _check_type_compatibility(canon, prof)

                # Preserve original confidence/method if unchanged from base suggestion
                base_sug = base_plan.suggestions.get(canon) if base_plan else None
                if base_sug and base_sug.source_column == chosen:
                    suggestions[canon] = MappingSuggestion(
                        canonical_field=canon,
                        source_column=chosen,
                        confidence=base_sug.confidence,
                        match_method=base_sug.match_method,
                        detected_type=prof.detected_type,
                        type_compatible=compatible,
                        is_ambiguous=base_sug.is_ambiguous,
                        competing_candidates=base_sug.competing_candidates,
                        notes=base_sug.notes,
                    )
                else:
                    suggestions[canon] = MappingSuggestion(
                        canonical_field=canon,
                        source_column=chosen,
                        confidence=1.0,
                        match_method="manual",
                        detected_type=prof.detected_type,
                        type_compatible=compatible,
                        is_ambiguous=False,
                        competing_candidates=base_sug.competing_candidates if base_sug else [],
                        notes=type_note or "Manually mapped by user",
                    )
                mapping[chosen] = canon
            else:
                suggestions[canon] = MappingSuggestion(
                    canonical_field=canon,
                    source_column=None,
                    confidence=0.0,
                    match_method="unmapped",
                    detected_type=None,
                    type_compatible=True,
                    is_ambiguous=False,
                    competing_candidates=[],
                    notes="Explicitly unmapped",
                )

        # Duplicate source assignment check
        for src_col, targets in used_sources.items():
            if len(targets) > 1:
                errors.append(
                    f"Source column '{src_col}' is assigned to multiple canonical fields: {', '.join(targets)}. "
                    "Each source column can only map to one field."
                )

        ambiguous_fields = [c for c, s in suggestions.items() if s.is_ambiguous]
        return self._validate_plan(
            df,
            suggestions,
            source_profiles,
            mapping,
            ambiguous_fields,
            extra_errors=errors,
        )

    def _validate_plan(
        self,
        df: pd.DataFrame,
        suggestions: dict[str, MappingSuggestion],
        source_profiles: dict[str, ColumnTypeProfile],
        mapping: dict[str, str],
        ambiguous_fields: list[str],
        extra_errors: list[str] | None = None,
    ) -> MappingPlan:
        """Validate required vs. optional fields, data types, and dataset capabilities."""
        errors: list[str] = list(extra_errors or [])
        warnings: list[str] = []

        if df.empty:
            errors.append("Dataset contains 0 rows.")

        mapped_fields = {canon for canon, sug in suggestions.items() if sug.source_column is not None}

        # Essential revenue requirement: (Quantity + UnitPrice) OR Revenue
        has_qty = "Quantity" in mapped_fields
        has_price = "UnitPrice" in mapped_fields
        has_rev = "Revenue" in mapped_fields

        if not ((has_qty and has_price) or has_rev):
            if has_qty and not has_price:
                errors.append(
                    "Essential revenue fields incomplete: 'Quantity' is mapped, but 'UnitPrice' "
                    "(or a direct 'Revenue' column) is missing."
                )
            elif has_price and not has_qty:
                errors.append(
                    "Essential revenue fields incomplete: 'UnitPrice' is mapped, but 'Quantity' "
                    "(or a direct 'Revenue' column) is missing."
                )
            else:
                errors.append(
                    "Missing required sales columns: map both 'Quantity' and 'UnitPrice', "
                    "or map a direct 'Revenue' (total sales) column."
                )

        # Type validation on mapped fields
        for canon in mapped_fields:
            sug = suggestions[canon]
            if sug.source_column is None:
                continue
            prof = source_profiles[sug.source_column]
            if prof.non_null_count == 0:
                warnings.append(f"Mapped column '{sug.source_column}' for '{canon}' contains only missing values.")
                continue

            if canon in {"Quantity", "UnitPrice", "Revenue"}:
                if prof.numeric_parse_rate == 0.0:
                    errors.append(
                        f"Column '{sug.source_column}' mapped to '{canon}' contains no valid numeric values "
                        f"(detected type: {prof.detected_type})."
                    )
                elif prof.numeric_parse_rate < 0.85:
                    warnings.append(
                        f"Column '{sug.source_column}' mapped to '{canon}' has "
                        f"{(1.0 - prof.numeric_parse_rate) * 100:.1f}% non-numeric values in sample."
                    )

            if canon == "InvoiceDate":
                if prof.date_parse_rate == 0.0 and prof.detected_type != "datetime":
                    errors.append(
                        f"Column '{sug.source_column}' mapped to 'InvoiceDate' could not be parsed as dates "
                        f"(detected type: {prof.detected_type})."
                    )
                elif prof.date_parse_rate < 0.85 and prof.detected_type != "datetime":
                    warnings.append(
                        f"Column '{sug.source_column}' mapped to 'InvoiceDate' has "
                        f"{(1.0 - prof.date_parse_rate) * 100:.1f}% unparseable dates in sample."
                    )

        if ambiguous_fields:
            warnings.append(
                "Ambiguous column match(es) detected for: "
                + ", ".join(ambiguous_fields)
                + ". Please review the mapping table below."
            )

        optional_unmapped = [
            col for col in ("InvoiceNo", "InvoiceDate", "Description", "StockCode", "CustomerID", "Country")
            if col not in mapped_fields
        ]
        if optional_unmapped:
            warnings.append(
                "Optional field(s) not present or unmapped: "
                + ", ".join(optional_unmapped)
                + ". RetailLens will compute only metrics supported by the mapped fields."
            )

        unmapped_sources = [col for col in df.columns if str(col) not in mapping]
        capabilities = compute_mapping_capabilities(mapped_fields)

        return MappingPlan(
            suggestions=suggestions,
            source_profiles=source_profiles,
            mapping=mapping,
            unmapped_source_columns=[str(c) for c in unmapped_sources],
            ambiguous_fields=ambiguous_fields,
            errors=errors,
            warnings=warnings,
            is_valid=len(errors) == 0,
            capabilities=capabilities,
        )

    @staticmethod
    def transform_dataframe(df: pd.DataFrame, mapping: dict[str, str]) -> pd.DataFrame:
        """Apply ``{source_column: canonical_field}`` mapping to produce a standardized dataframe.

        Unmapped columns are preserved if their names do not collide with canonical targets.
        Currency-formatted numeric fields are safely normalized.
        """
        out = df.copy()
        out.columns = [str(c).strip() for c in out.columns]

        rename_map: dict[str, str] = {}
        used_names: set[str] = set()

        for src, canon in mapping.items():
            src_clean = str(src).strip()
            if src_clean in out.columns and canon not in used_names:
                rename_map[src_clean] = canon
                used_names.add(canon)

        # Avoid collisions with unmapped source columns that happen to share a canonical name
        for col in list(out.columns):
            if col not in rename_map and col in used_names:
                suffix = 1
                candidate = f"{col}_raw_{suffix}"
                while candidate in out.columns or candidate in used_names:
                    suffix += 1
                    candidate = f"{col}_raw_{suffix}"
                rename_map[col] = candidate
                used_names.add(candidate)

        out = out.rename(columns=rename_map)

        # Normalize currency-formatted strings on numeric canonical columns
        for num_col in ("Quantity", "UnitPrice", "Revenue"):
            if num_col in out.columns and not pd.api.types.is_numeric_dtype(out[num_col]):
                out[num_col] = clean_numeric_series(out[num_col])

        return out
