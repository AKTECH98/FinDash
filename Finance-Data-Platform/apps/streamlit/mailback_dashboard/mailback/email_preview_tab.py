"""Email Preview tab — Gmail verification queue with inspector modal."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from apps.streamlit.mailback_dashboard import components
from apps.streamlit.mailback_dashboard.mailback.email_review_modal import (
    open_email_review_modal,
)
from apps.streamlit.mailback_dashboard.mailback.filters import (
    attach_broker_codes,
    filter_emails_by_broker_code,
    render_registrar_filter,
)
from apps.streamlit.mailback_dashboard.mailback.lambda_dashboard import (
    _cached_load,
    ensure_selected_run,
)
from apps.streamlit.mailback_dashboard.styles import inject_main_css
from services.mailback.aws.run_summary import local_runs_dir
from services.mailback.queries.dashboard_queries import (
    ReportFilters,
    query_local_email_preview_rows,
)
from services.mailback.use_cases.get_email_preview_rows import (
    LAMBDA_NO_CONTENT_METADATA_TAB,
    LOCAL_CATEGORY_TABS,
    PREVIEW_CATEGORY_TABS,
    PREVIEW_DISPLAY_COLUMNS,
    PREVIEW_FAILED_DISPLAY_COLUMNS,
    apply_registrar_to_preview,
    apply_broker_filter_to_preview,
    attach_failure_reason_column,
    build_local_email_preview_rows,
    enrich_preview_rows_from_db,
    filter_lambda_preview_by_tab,
    filter_local_preview_by_tab,
    get_lambda_email_preview_rows,
)
from services.mailback.use_cases.get_lambda_run_history import (
    apply_registrar_filter,
    filter_to_run,
    get_runs_cache_key,
)

_SOURCE_OPTIONS = ("Lambda runs", "Local reports")

_TAB_SHORT_LABELS: dict[str, str] = {
    "All emails": "All",
    LAMBDA_NO_CONTENT_METADATA_TAB: "No Content",
}


def _category_tab_labels(
    tab_names: list[str],
    preview_df: pd.DataFrame,
    filter_fn,
) -> list[str]:
    """Build st.tabs labels with counts from the filtered preview dataframe."""
    labels: list[str] = []
    for tab_name in tab_names:
        count = len(filter_fn(preview_df, tab_name))
        short = _TAB_SHORT_LABELS.get(tab_name, tab_name)
        labels.append(f"{short} ({count})")
    return labels


@st.cache_data(ttl=30)
def _cached_local_preview_raw(broker_key: tuple[str, ...]) -> pd.DataFrame:
    return query_local_email_preview_rows(
        ReportFilters(
            exclude_no_content=False,
            broker_codes=list(broker_key) if broker_key else None,
        )
    )


def _load_local_preview(broker_key: tuple[str, ...]) -> pd.DataFrame:
    """Build preview rows fresh so hidden columns stay in sync with query schema."""
    return build_local_email_preview_rows(_cached_local_preview_raw(broker_key))


def clear_email_preview_cache() -> None:
    """Invalidate cached Email Preview data (e.g. after Refresh)."""
    _cached_local_preview_raw.clear()


def _selected_preview_row(
    preview_df: pd.DataFrame,
    selection,
) -> pd.Series | None:
    selected_rows = selection.selection.rows if selection.selection else []
    if not selected_rows:
        return None
    row_idx = selected_rows[0]
    if row_idx >= len(preview_df):
        return None
    return preview_df.iloc[row_idx]


def _render_preview_table(
    preview_df: pd.DataFrame,
    *,
    table_key: str,
    display_columns: list[str] | None = None,
) -> pd.Series | None:
    if preview_df.empty:
        st.caption("No emails match the current filters.")
        return None

    columns = display_columns or PREVIEW_DISPLAY_COLUMNS
    indexed_df = preview_df.reset_index(drop=True)
    display_df = indexed_df[columns]
    selection = st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key=table_key,
    )
    return _selected_preview_row(indexed_df, selection)


def _render_category_tab(
    preview_df: pd.DataFrame,
    *,
    tab_name: str,
    table_key: str,
    source: str,
    filter_fn,
) -> None:
    view = filter_fn(preview_df, tab_name)

    display_columns = PREVIEW_DISPLAY_COLUMNS
    if tab_name == "Failed":
        view = attach_failure_reason_column(view, source=source)
        display_columns = PREVIEW_FAILED_DISPLAY_COLUMNS

    selected_row = _render_preview_table(
        view,
        table_key=table_key,
        display_columns=display_columns,
    )
    if selected_row is None and not view.empty:
        st.caption("Select a row to open the inspector.")
    elif selected_row is not None:
        open_email_review_modal(selected_row, source=source)


def _render_lambda_preview() -> None:
    folder = str(local_runs_dir())
    root = Path(folder)
    if not root.is_dir():
        st.warning(f"Run manifests folder not found: `{folder}`.")
        return

    cache_key = get_runs_cache_key(root)
    runs_df, emails_df, files_df = _cached_load(folder, cache_key)
    if runs_df.empty:
        st.info(f"No `.json` run manifests in `{folder}`.")
        return

    selected_run = ensure_selected_run(runs_df)
    selected_run = components.render_run_selector(
        runs_df,
        selected_run,
        key="email_preview_lambda_run_select",
    )
    _, emails_sel, files_sel = filter_to_run(runs_df, emails_df, files_df, selected_run)
    emails_sel = attach_broker_codes(emails_sel)
    broker_key = components.get_broker_code_filter_key()
    emails_sel = filter_emails_by_broker_code(emails_sel, broker_key)

    registrars = render_registrar_filter(key="email_preview_lambda_registrar_pills")
    emails_sel, files_sel = apply_registrar_filter(emails_sel, files_sel, registrars)
    preview_df = enrich_preview_rows_from_db(
        get_lambda_email_preview_rows(emails_sel, files_sel)
    )
    preview_df = apply_broker_filter_to_preview(preview_df, list(broker_key))

    tab_names = PREVIEW_CATEGORY_TABS
    tabs = st.tabs(_category_tab_labels(tab_names, preview_df, filter_lambda_preview_by_tab))
    for tab_name, tab in zip(tab_names, tabs, strict=True):
        with tab:
            _render_category_tab(
                preview_df,
                tab_name=tab_name,
                table_key=f"email_preview_lambda_{tab_name}",
                source=_SOURCE_OPTIONS[0],
                filter_fn=filter_lambda_preview_by_tab,
            )


def _render_local_preview() -> None:
    broker_key = components.get_broker_code_filter_key()
    preview_df = _load_local_preview(broker_key)
    registrars = render_registrar_filter(key="email_preview_local_registrar_pills")
    preview_df = apply_registrar_to_preview(preview_df, registrars)

    tab_names = LOCAL_CATEGORY_TABS
    tabs = st.tabs(_category_tab_labels(tab_names, preview_df, filter_local_preview_by_tab))
    for tab_name, tab in zip(tab_names, tabs, strict=True):
        with tab:
            _render_category_tab(
                preview_df,
                tab_name=tab_name,
                table_key=f"email_preview_local_{tab_name}",
                source=_SOURCE_OPTIONS[1],
                filter_fn=filter_local_preview_by_tab,
            )


def render_email_preview_tab() -> None:
    inject_main_css()

    source = st.segmented_control(
        "Source",
        _SOURCE_OPTIONS,
        default=_SOURCE_OPTIONS[0],
        key="email_preview_source",
    )

    if source == _SOURCE_OPTIONS[1]:
        _render_local_preview()
    else:
        _render_lambda_preview()
