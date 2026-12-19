"""Shared UI components, SaaS dark-mode styling, and session state helpers for RetailLens."""

from __future__ import annotations

import html
import json
from typing import Any

import pandas as pd
import streamlit as st

from src.config import APP_NAME, APP_SUBTITLE, LOGO_PATH, THEME_COLORS, UCI_DATASET_URL
from src.database import get_active_dataset, list_datasets, load_dataset_transactions, set_active_dataset


def configure_page(page_title: str) -> None:
    """Configure Streamlit page metadata and inject the RetailLens SaaS theme."""
    icon = str(LOGO_PATH) if LOGO_PATH.exists() else None
    st.set_page_config(
        page_title=f"{page_title} | {APP_NAME}",
        page_icon=icon,
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_saas_css()


def inject_saas_css() -> None:
    """Inject refined commercial dark-mode CSS styles across the app."""
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        }}

        .stApp {{
            background: radial-gradient(circle at top right, #111b2e 0%, {THEME_COLORS['bg_primary']} 45%);
            color: {THEME_COLORS['text_primary']};
        }}

        /* Sidebar refinement */
        [data-testid="stSidebar"] {{
            background-color: {THEME_COLORS['bg_secondary']};
            border-right: 1px solid {THEME_COLORS['border']};
        }}

        [data-testid="stSidebarNav"] {{
            padding-top: 0.5rem;
        }}

        /* Hide default Streamlit deploy button and footer clutter */
        #MainMenu {{visibility: hidden;}}
        footer {{visibility: hidden;}}
        [data-testid="stAppDeployButton"] {{display: none;}}
        [data-testid="stToolbar"] {{right: 1rem;}}

        /* Headings */
        h1, h2, h3, h4 {{
            color: {THEME_COLORS['text_primary']};
            letter-spacing: -0.02em;
            font-weight: 600;
        }}

        /* Custom SaaS Header Banner */
        .rl-header {{
            background: linear-gradient(135deg, #131B29 0%, #172338 100%);
            border: 1px solid {THEME_COLORS['border']};
            border-radius: 14px;
            padding: 1.25rem 1.5rem;
            margin-bottom: 1.25rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: nowrap;
            gap: 1.25rem;
        }}
        .rl-header-title {{
            font-size: 1.55rem;
            font-weight: 700;
            color: {THEME_COLORS['text_primary']};
            margin: 0;
            line-height: 1.2;
        }}
        .rl-header-sub {{
            font-size: 0.9rem;
            color: {THEME_COLORS['text_secondary']};
            margin-top: 0.25rem;
        }}
        .rl-badge {{
            display: inline-block;
            white-space: nowrap;
            flex-shrink: 0;
            padding: 0.28rem 0.72rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            letter-spacing: 0.02em;
            border: 1px solid rgba(56, 189, 248, 0.35);
            background: rgba(56, 189, 248, 0.12);
            color: {THEME_COLORS['accent_primary']};
        }}
        .rl-badge-success {{
            border-color: rgba(16, 185, 129, 0.35);
            background: rgba(16, 185, 129, 0.12);
            color: {THEME_COLORS['success']};
        }}
        .rl-badge-warn {{
            border-color: rgba(245, 158, 11, 0.35);
            background: rgba(245, 158, 11, 0.12);
            color: {THEME_COLORS['warning']};
        }}

        /* Interactive KPI Cards */
        .rl-kpi-card {{
            background: {THEME_COLORS['bg_card']};
            border: 1px solid {THEME_COLORS['border']};
            border-radius: 12px;
            padding: 1rem 1.15rem;
            transition: transform 0.16s ease, border-color 0.16s ease, background-color 0.16s ease;
            height: 100%;
        }}
        .rl-kpi-card:hover {{
            transform: translateY(-2px);
            border-color: {THEME_COLORS['accent_primary']};
            background: {THEME_COLORS['bg_card_hover']};
        }}
        .rl-kpi-label {{
            font-size: 0.75rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: {THEME_COLORS['text_secondary']};
            margin-bottom: 0.35rem;
        }}
        .rl-kpi-value {{
            font-size: 1.55rem;
            font-weight: 700;
            color: {THEME_COLORS['text_primary']};
            line-height: 1.2;
        }}
        .rl-kpi-sub {{
            font-size: 0.78rem;
            color: {THEME_COLORS['text_muted']};
            margin-top: 0.35rem;
        }}

        /* Panel containers */
        .rl-panel {{
            background: {THEME_COLORS['bg_card']};
            border: 1px solid {THEME_COLORS['border']};
            border-radius: 12px;
            padding: 1.15rem 1.25rem;
            margin-bottom: 1rem;
        }}
        .rl-panel-title {{
            font-size: 0.95rem;
            font-weight: 600;
            color: {THEME_COLORS['text_primary']};
            margin-bottom: 0.45rem;
        }}
        .rl-panel-text {{
            font-size: 0.86rem;
            color: {THEME_COLORS['text_secondary']};
            line-height: 1.5;
        }}

        /* Buttons & Tabs */
        .stButton > button, .stDownloadButton > button {{
            border-radius: 8px;
            font-weight: 500;
            border: 1px solid {THEME_COLORS['border']};
            transition: all 0.15s ease;
        }}
        .stTabs [data-baseweb="tab-list"] {{
            gap: 0.4rem;
            border-bottom: 1px solid {THEME_COLORS['border']};
        }}
        .stTabs [data-baseweb="tab"] {{
            background-color: transparent;
            border-radius: 8px 8px 0 0;
            padding: 0.5rem 1rem;
            color: {THEME_COLORS['text_secondary']};
        }}
        .stTabs [aria-selected="true"] {{
            background-color: {THEME_COLORS['bg_card']};
            color: {THEME_COLORS['accent_primary']};
            border-bottom: 2px solid {THEME_COLORS['accent_primary']};
        }}

        /* Dataframes */
        [data-testid="stDataFrame"] {{
            border: 1px solid {THEME_COLORS['border']};
            border-radius: 10px;
            overflow: hidden;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def get_currency_symbol() -> str:
    """Return the user-selected currency symbol from session state (defaults to £ for UCI Online Retail)."""
    return str(st.session_state.get("currency_symbol", "£"))


def ensure_active_dataset_loaded() -> None:
    """Hydrate session state from SQLite if no active dataset is currently in memory."""
    if "active_df" in st.session_state and isinstance(st.session_state["active_df"], pd.DataFrame):
        if not st.session_state["active_df"].empty:
            return

    meta, df = get_active_dataset()
    if meta is not None and not df.empty:
        st.session_state["active_dataset_meta"] = meta
        st.session_state["active_df"] = df
        if meta.get("cleaning_report_json"):
            try:
                st.session_state["cleaning_report"] = json.loads(meta["cleaning_report_json"])
            except json.JSONDecodeError:
                pass


def render_sidebar_brand_and_status() -> None:
    """Render sidebar brand block, active dataset summary, and currency selector."""
    ensure_active_dataset_loaded()

    with st.sidebar:
        if LOGO_PATH.exists():
            col_logo, col_text = st.columns([1, 3])
            with col_logo:
                st.image(str(LOGO_PATH), width=46)
            with col_text:
                st.markdown(f"### {APP_NAME}")
                st.caption(APP_SUBTITLE)
        else:
            st.markdown(f"### {APP_NAME}")
            st.caption(APP_SUBTITLE)

        st.divider()

        # Currency selector
        currencies = ["£", "$", "€"]
        current_curr = st.session_state.get("currency_symbol", "£")
        selected_curr = st.selectbox(
            "Display Currency",
            currencies,
            index=currencies.index(current_curr) if current_curr in currencies else 0,
            help="Controls currency symbol formatting across KPIs, charts, and exported reports.",
        )
        st.session_state["currency_symbol"] = selected_curr

        # Active dataset switcher
        datasets = list_datasets()
        if datasets:
            active_meta = st.session_state.get("active_dataset_meta") or datasets[0]
            options = {int(d["id"]): f"{d['name']} ({d['cleaned_rows']:,} rows)" for d in datasets}
            current_id = int(active_meta["id"]) if int(active_meta["id"]) in options else list(options.keys())[0]
            chosen_id = st.selectbox(
                "Active Dataset",
                options=list(options.keys()),
                format_func=lambda ds_id: options[ds_id],
                index=list(options.keys()).index(current_id),
            )
            if chosen_id != current_id:
                set_active_dataset(chosen_id)
                meta = next(d for d in datasets if int(d["id"]) == chosen_id)
                st.session_state["active_dataset_meta"] = meta
                st.session_state["active_df"] = load_dataset_transactions(chosen_id)
                st.session_state["raw_df"] = None
                st.rerun()

            meta = st.session_state.get("active_dataset_meta", active_meta)
            status_cls = "rl-badge-success" if str(meta.get("cleaning_status", "")).lower() == "cleaned" else "rl-badge-warn"
            st.markdown(
                f"""
                <div class="rl-panel" style="margin-top:0.65rem; padding:0.85rem;">
                    <div style="font-size:0.75rem; color:{THEME_COLORS['text_muted']}; text-transform:uppercase;">Dataset Status</div>
                    <div style="margin-top:0.35rem; font-size:0.85rem; font-weight:600; color:{THEME_COLORS['text_primary']};">{html.escape(str(meta.get('name', 'Dataset')))}</div>
                    <div style="margin-top:0.35rem;"><span class="rl-badge {status_cls}">{html.escape(str(meta.get('cleaning_status', 'Loaded')))}</span></div>
                    <div style="margin-top:0.5rem; font-size:0.78rem; color:{THEME_COLORS['text_secondary']};">
                        Records: {int(meta.get('cleaned_rows', 0)):,}<br>
                        Period: {html.escape(str(meta.get('date_min') or 'N/A'))} to {html.escape(str(meta.get('date_max') or 'N/A'))}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.info("No dataset persisted yet. Upload a CSV or Excel file on the Home page to get started.")


def render_page_header(title: str, subtitle: str, badge_text: str | None = None) -> None:
    """Render a consistent SaaS page header banner."""
    badge_html = f'<span class="rl-badge">{html.escape(badge_text)}</span>' if badge_text else ""
    st.markdown(
        f"""
        <div class="rl-header">
            <div>
                <div class="rl-header-title">{html.escape(title)}</div>
                <div class="rl-header-sub">{html.escape(subtitle)}</div>
            </div>
            <div>{badge_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_cards(items: list[dict[str, str]]) -> None:
    """Render a responsive row of styled SaaS KPI cards."""
    cols = st.columns(len(items))
    for col, item in zip(cols, items):
        label = html.escape(item.get("label", ""))
        value = html.escape(item.get("value", ""))
        sub = html.escape(item.get("sub", ""))
        with col:
            st.markdown(
                f"""
                <div class="rl-kpi-card">
                    <div class="rl-kpi-label">{label}</div>
                    <div class="rl-kpi-value">{value}</div>
                    <div class="rl-kpi-sub">{sub}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_info_panel(title: str, body: str) -> None:
    """Render an explanatory SaaS card for metrics and methodology notes."""
    st.markdown(
        f"""
        <div class="rl-panel">
            <div class="rl-panel-title">{html.escape(title)}</div>
            <div class="rl-panel-text">{html.escape(body)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_uci_onboarding_prompt() -> None:
    """Display clear instructions for downloading and importing the UCI Online Retail dataset."""
    st.warning("No active dataset is currently loaded. Upload a retail dataset on the Home page or Dataset Manager.")
    st.markdown(
        f"""
        <div class="rl-panel">
            <div class="rl-panel-title">Recommended Real Dataset: UCI Online Retail</div>
            <div class="rl-panel-text">
                RetailLens is designed for real-world retail transaction logs and does not fabricate demo data.<br><br>
                <strong>How to obtain and load the UCI Online Retail dataset:</strong><br>
                1. Visit the UCI Machine Learning Repository: <a href="{UCI_DATASET_URL}" target="_blank" style="color:#38BDF8;">{UCI_DATASET_URL}</a><br>
                2. Click <strong>Download</strong> to retrieve the archive containing <code>Online Retail.xlsx</code> (541,909 real UK retail transactions).<br>
                3. Open the <strong>Home</strong> page in RetailLens and upload <code>Online Retail.xlsx</code> (or a converted <code>.csv</code> file).<br>
                4. You can also upload any compatible CSV or Excel retail dataset containing at least <code>Quantity</code> and <code>UnitPrice</code> columns.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def get_active_dataframe() -> pd.DataFrame:
    """Return the active dataframe from session state or SQLite."""
    ensure_active_dataset_loaded()
    df = st.session_state.get("active_df")
    if isinstance(df, pd.DataFrame):
        return df
    return pd.DataFrame()
