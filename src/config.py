"""Central configuration, constants, canonical schema, aliases, and logging setup for RetailLens."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

# Project directory layout (relative to RetailLens root)
BASE_DIR: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = BASE_DIR / "data"
REPORTS_DIR: Path = BASE_DIR / "reports"
ASSETS_DIR: Path = BASE_DIR / "assets"
SCREENSHOTS_DIR: Path = BASE_DIR / "screenshots"
LOGS_DIR: Path = BASE_DIR / "logs"

DEFAULT_DB_PATH: Path = DATA_DIR / "retaillens.db"
LOGO_PATH: Path = ASSETS_DIR / "logo.png"

APP_NAME: str = "RetailLens"
APP_SUBTITLE: str = "Retail Intelligence & Analytics Platform"
UCI_DATASET_URL: str = "https://archive.ics.uci.edu/dataset/352/online+retail"

# Canonical column schema metadata
CANONICAL_FIELDS: dict[str, dict[str, Any]] = {
    "Quantity": {
        "expected_type": "numeric",
        "requirement": "Required (with UnitPrice) or Revenue",
        "description": "Units sold per line item",
    },
    "UnitPrice": {
        "expected_type": "numeric",
        "requirement": "Required (with Quantity) or Revenue",
        "description": "Selling price per unit (excluding cost)",
    },
    "Revenue": {
        "expected_type": "numeric",
        "requirement": "Alternative Required (if no Quantity + UnitPrice)",
        "description": "Direct line-item or order total sales amount",
    },
    "InvoiceNo": {
        "expected_type": "identifier",
        "requirement": "Optional",
        "description": "Order, invoice, or receipt identifier",
    },
    "InvoiceDate": {
        "expected_type": "datetime",
        "requirement": "Optional",
        "description": "Transaction timestamp or order date",
    },
    "StockCode": {
        "expected_type": "identifier",
        "requirement": "Optional",
        "description": "SKU, item code, or product ID",
    },
    "Description": {
        "expected_type": "text",
        "requirement": "Optional",
        "description": "Product name or line-item description",
    },
    "CustomerID": {
        "expected_type": "identifier",
        "requirement": "Optional",
        "description": "Customer, client, or account identifier",
    },
    "Country": {
        "expected_type": "categorical",
        "requirement": "Optional",
        "description": "Country, market, or geographic region",
    },
}

CANONICAL_COLUMNS: tuple[str, ...] = (
    "InvoiceNo",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "UnitPrice",
    "CustomerID",
    "Country",
)

ALL_MAPPABLE_COLUMNS: tuple[str, ...] = tuple(CANONICAL_FIELDS.keys())

REQUIRED_COLUMNS: tuple[str, ...] = ("Quantity", "UnitPrice")

# Configurable alias dictionary grouped by canonical RetailLens field
DEFAULT_FIELD_ALIASES: dict[str, list[str]] = {
    "InvoiceNo": [
        "invoiceno",
        "invoice_no",
        "invoice",
        "invoice_id",
        "invoice_number",
        "orderid",
        "order_id",
        "order_no",
        "order_number",
        "order",
        "transaction_id",
        "trans_id",
        "txn_id",
        "receipt_no",
        "receipt_id",
        "bill_no",
        "ticket_id",
        "sale_id",
        "doc_no",
    ],
    "StockCode": [
        "stockcode",
        "stock_code",
        "sku",
        "productid",
        "product_id",
        "product_code",
        "item_id",
        "itemcode",
        "item_code",
        "part_no",
        "part_number",
        "upc",
        "ean",
        "barcode",
        "article_id",
        "prod_id",
    ],
    "Description": [
        "description",
        "productname",
        "product_name",
        "itemdescription",
        "item_description",
        "product_description",
        "item_name",
        "product",
        "item",
        "title",
        "product_title",
        "merchandise",
        "goods",
        "article_name",
        "sku_name",
    ],
    "Quantity": [
        "quantity",
        "qty",
        "units",
        "unit_sold",
        "units_sold",
        "items_sold",
        "num_items",
        "order_qty",
        "item_quantity",
        "sold_qty",
        "qty_ordered",
        "quantity_ordered",
    ],
    "InvoiceDate": [
        "invoicedate",
        "invoice_date",
        "orderdate",
        "order_date",
        "order_dt",
        "date",
        "transaction_date",
        "trans_date",
        "txn_date",
        "sale_date",
        "sales_date",
        "purchase_date",
        "created_at",
        "timestamp",
        "datetime",
    ],
    "UnitPrice": [
        "unitprice",
        "unit_price",
        "price",
        "selling_price",
        "sale_price",
        "item_price",
        "rate",
        "price_each",
        "retail_price",
        "list_price",
        "unit_rate",
    ],
    "Revenue": [
        "revenue",
        "sales",
        "total_sales",
        "total_amount",
        "amount",
        "line_total",
        "subtotal",
        "gross_sales",
        "net_sales",
        "order_total",
        "total_price",
        "sales_amount",
        "turnover",
        "total_revenue",
        "extended_price",
    ],
    "CustomerID": [
        "customerid",
        "customer_id",
        "cust_id",
        "clientid",
        "client_id",
        "buyer_id",
        "account_id",
        "user_id",
        "member_id",
        "customer_code",
        "client_code",
        "customer_name",
        "customer",
        "client",
        "buyer",
    ],
    "Country": [
        "country",
        "country_name",
        "nation",
        "market",
        "region",
        "territory",
        "shipping_country",
        "billing_country",
        "location",
    ],
}

# Flat lookup dictionary derived from DEFAULT_FIELD_ALIASES for fast exact matching
COLUMN_ALIASES: dict[str, str] = {
    alias: canonical
    for canonical, aliases in DEFAULT_FIELD_ALIASES.items()
    for alias in aliases
}

# SaaS Dark Theme Palette
THEME_COLORS: dict[str, str] = {
    "bg_primary": "#0B0F17",
    "bg_secondary": "#131B29",
    "bg_card": "#172030",
    "bg_card_hover": "#1E293B",
    "border": "#263244",
    "text_primary": "#F8FAFC",
    "text_secondary": "#94A3B8",
    "text_muted": "#64748B",
    "accent_primary": "#38BDF8",
    "accent_secondary": "#6366F1",
    "success": "#10B981",
    "warning": "#F59E0B",
    "danger": "#EF4444",
    "chart_palette": "#38BDF8",
}

CHART_COLOR_SEQUENCE: list[str] = [
    "#38BDF8",
    "#6366F1",
    "#10B981",
    "#F59E0B",
    "#EC4899",
    "#8B5CF6",
    "#14B8A6",
    "#F97316",
    "#06B6D4",
    "#84CC16",
]


def ensure_directories() -> None:
    """Ensure required application directories exist."""
    for directory in (DATA_DIR, REPORTS_DIR, ASSETS_DIR, SCREENSHOTS_DIR, LOGS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def get_logger(name: str = "retaillens") -> logging.Logger:
    """Return a configured logger writing to both console and rotating file."""
    ensure_directories()
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    try:
        file_handler = logging.FileHandler(LOGS_DIR / "retaillens.log", encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError:
        # Keep console logging active even if file logging cannot initialize
        pass

    logger.propagate = False
    return logger
