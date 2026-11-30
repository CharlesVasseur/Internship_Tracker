"""Firms landing page helpers and renderer."""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping, Sequence
from datetime import date
import sqlite3

from tracker.models import APPLICATION_STAGES
from tracker.opportunity_filter import normalize_text
from tracker.queries import (
    count_review_opportunities_by_firm,
    get_filter_options,
    list_firm_application_details,
    list_firms,
    list_latest_check_results,
)
from tracker.ui.table_edits import apply_table_edits


FIRM_COLUMNS = (
    "Open",
    "Firm",
    "Location",
    "Priority",
    "Stage",
    "Next action",
    "Due",
    "Opportunities",
    "Last check",
    "Careers",
)

COUNTRY_FILTER_KEY = "firms_country_filter"
PRIORITY_FILTER_KEY = "firms_priority_filter"
STAGE_FILTER_KEY = "firms_stage_filter"
SEARCH_FILTER_KEY = "firms_search_filter"
FILTER_STATE_KEY = "firms_filter_state"
EDITOR_VERSION_KEY = "firms_editor_version"
EDITOR_SNAPSHOT_KEY = "firms_editor_snapshot"
EDITOR_MESSAGES_KEY = "firms_editor_messages"
OPEN_BUTTON_KEY = "firms_open_button"
FIRMS_VIEW_KEY = "firms_view"
SELECTED_FIRM_ID_KEY = "selected_firm_id"


def clear_filter_state(state: MutableMapping[str, object]) -> None:
    """Reset the four filter widgets and their saved values."""
    state[COUNTRY_FILTER_KEY] = []
    state[PRIORITY_FILTER_KEY] = []
    state[STAGE_FILTER_KEY] = []
    state[SEARCH_FILTER_KEY] = ""
    state[FILTER_STATE_KEY] = {
        "countries": [],
        "priorities": [],
        "stages": [],
        "search": "",
    }


def _clear_filter_callback() -> None:
    """Clear filters before Streamlit redraws their keyed widgets."""
    import streamlit as st

    clear_filter_state(st.session_state)


def filter_firms(
    firms: Sequence[dict],
    countries: Sequence[str] | None = None,
    priorities: Sequence[str] | None = None,
    stages: Sequence[str] | None = None,
    search: str | None = None,
    application_stages_by_firm: Mapping[int, set[str]] | None = None,
) -> list[dict]:
    """Filter firms by their fields and any of their applications' stages."""
    normalized_search = normalize_text(search)
    filtered = []
    for firm in firms:
        if countries and firm.get("country") not in countries:
            continue
        if priorities and firm.get("priority") not in priorities:
            continue
        if stages:
            firm_id = firm.get("firm_id")
            firm_stages = (
                application_stages_by_firm.get(firm_id, set())
                if application_stages_by_firm is not None
                else set()
            )
            if not firm_stages:
                latest_stage = firm.get("stage")
                firm_stages = {latest_stage} if latest_stage else set()
            if not any(stage in firm_stages for stage in stages):
                continue
        if normalized_search:
            searchable_text = normalize_text(
                f"{firm.get('name') or ''} {firm.get('employer_key') or ''}"
            )
            if normalized_search not in searchable_text:
                continue
        filtered.append(firm)
    return filtered


def build_firm_rows(
    firms: Sequence[dict],
    applications_by_firm: Mapping[int, dict],
    review_counts_by_firm: Mapping[int, int],
    checks_by_firm: Mapping[int, dict],
) -> list[dict]:
    """Build the visible table fields plus the hidden firm-ID mapping."""
    rows = []
    for firm in firms:
        firm_id = firm["firm_id"]
        application = applications_by_firm.get(firm_id, {})
        stage = firm.get("stage") or ""

        country = firm.get("country") or ""
        city = firm.get("city") or ""
        location = " · ".join(value for value in (country, city) if value)
        review_count = review_counts_by_firm.get(firm_id, 0)
        check = checks_by_firm.get(firm_id)
        if check is None:
            last_check = "never"
        else:
            checked_at = (check.get("checked_at") or "")[:10]
            result = check.get("result") or ""
            last_check = f"{checked_at or 'date unknown'} · {result}"

        careers = ""
        if firm.get("source_type") in {"careers_page", "direct_posting"}:
            careers = firm.get("careers_url") or ""

        rows.append(
            {
                "Open": "Open",
                "Firm": firm.get("name") or "",
                "Location": location,
                "Priority": firm.get("priority") or "",
                "Stage": stage,
                "Next action": application.get("next_action") or "",
                "Due": application.get("next_action_date") or "",
                "Opportunities": (
                    f"{review_count} to review" if review_count else "-"
                ),
                "Last check": last_check,
                "Careers": careers,
                "_firm_id": firm_id,
            }
        )
    return rows


def firm_id_for_row(rows: Sequence[Mapping[str, object]], position: int) -> int | None:
    """Return a table row's firm ID, or None when its position is invalid."""
    if position < 0 or position >= len(rows):
        return None
    firm_id = rows[position].get("_firm_id")
    if isinstance(firm_id, int) and not isinstance(firm_id, bool):
        return firm_id
    return None


def render_firms_list(connection: sqlite3.Connection) -> None:
    """Render the filterable, editable Firms landing table."""
    import streamlit as st

    editor_version = st.session_state.setdefault(EDITOR_VERSION_KEY, 0)
    editor_key = f"firms_editor_{editor_version}"
    editor_state = st.session_state.get(editor_key, {})
    edited_rows = (
        editor_state.get("edited_rows", {})
        if isinstance(editor_state, Mapping)
        else {}
    )
    if edited_rows:
        st.session_state[EDITOR_MESSAGES_KEY] = apply_table_edits(
            connection,
            st.session_state.get(EDITOR_SNAPSHOT_KEY, []),
            edited_rows,
            date.today(),
        )
        st.session_state[EDITOR_VERSION_KEY] = editor_version + 1
        st.rerun()

    options = get_filter_options(connection)
    saved_filters = st.session_state.get(FILTER_STATE_KEY, {})
    for widget_key, filter_name, default in (
        (COUNTRY_FILTER_KEY, "countries", []),
        (PRIORITY_FILTER_KEY, "priorities", []),
        (STAGE_FILTER_KEY, "stages", []),
        (SEARCH_FILTER_KEY, "search", ""),
    ):
        st.session_state.setdefault(
            widget_key,
            saved_filters.get(filter_name, default),
        )

    (
        country_column,
        priority_column,
        stage_column,
        search_column,
        clear_column,
    ) = st.columns(5, vertical_alignment="bottom")
    countries = country_column.multiselect(
        "Country",
        options["countries"],
        key=COUNTRY_FILTER_KEY,
    )
    priorities = priority_column.multiselect(
        "Priority",
        options["priorities"],
        key=PRIORITY_FILTER_KEY,
    )
    stages = stage_column.segmented_control(
        "Stage",
        options["stages"],
        selection_mode="multi",
        key=STAGE_FILTER_KEY,
    )
    search = search_column.text_input(
        "Name or employer key",
        key=SEARCH_FILTER_KEY,
    )
    clear_column.button(
        "Clear filters",
        on_click=_clear_filter_callback,
        use_container_width=True,
    )
    st.session_state[FILTER_STATE_KEY] = {
        "countries": countries,
        "priorities": priorities,
        "stages": stages or [],
        "search": search or "",
    }

    all_firms = list_firms(connection)
    application_rows = list_firm_application_details(connection)
    applications_by_firm = {}
    application_stages_by_firm = {}
    for application in application_rows:
        firm_id = application["firm_id"]
        applications_by_firm[firm_id] = application
        application_stages_by_firm.setdefault(firm_id, set()).add(
            application["stage"]
        )

    shown_firms = filter_firms(
        all_firms,
        countries=countries,
        priorities=priorities,
        stages=stages,
        search=search,
        application_stages_by_firm=application_stages_by_firm,
    )
    review_counts = count_review_opportunities_by_firm(connection)
    checks_by_firm = {
        check["firm_id"]: check
        for check in list_latest_check_results(connection)
    }
    rows = build_firm_rows(
        shown_firms,
        applications_by_firm,
        review_counts,
        checks_by_firm,
    )
    applications_count_by_firm = {
        firm["firm_id"]: firm.get("n_applications", 0)
        for firm in all_firms
    }
    st.session_state[EDITOR_SNAPSHOT_KEY] = [
        {
            "firm_id": row["_firm_id"],
            "firm_name": row["Firm"],
            "application_id": applications_by_firm.get(
                row["_firm_id"], {}
            ).get("application_id"),
            "n_applications": applications_count_by_firm.get(
                row["_firm_id"], 0
            ),
            "Stage": row["Stage"],
            "Next action": row["Next action"],
            "Due": row["Due"],
        }
        for row in rows
    ]

    employers = {
        firm["employer_key"]
        for firm in all_firms
        if firm.get("employer_key") is not None
    }
    st.caption(
        f"{len(all_firms)} firms · {len(employers)} employers · "
        f"showing {len(rows)}"
    )
    for message in st.session_state.pop(EDITOR_MESSAGES_KEY, []):
        if message["kind"] == "success":
            st.success(message["text"])
        else:
            st.error(message["text"])

    click = (
        st.session_state[OPEN_BUTTON_KEY]
        if OPEN_BUTTON_KEY in st.session_state
        else None
    )
    if click is not None:
        position = click["row"]
        selected_firm_id = firm_id_for_row(rows, position)
        if selected_firm_id is not None:
            st.session_state[SELECTED_FIRM_ID_KEY] = selected_firm_id
            st.session_state[FIRMS_VIEW_KEY] = "detail"
            st.rerun()

    st.data_editor(
        rows,
        width="stretch",
        height="content",
        hide_index=True,
        num_rows="fixed",
        column_order=FIRM_COLUMNS,
        disabled=[
            "Firm",
            "Location",
            "Priority",
            "Opportunities",
            "Last check",
            "Careers",
            "_firm_id",
        ],
        column_config={
            "Open": st.column_config.ButtonColumn(
                "Open",
                key=OPEN_BUTTON_KEY,
            ),
            "Stage": st.column_config.SelectboxColumn(
                "Stage",
                options=APPLICATION_STAGES,
                required=True,
            ),
            "Next action": st.column_config.TextColumn("Next action"),
            "Due": st.column_config.TextColumn(
                "Due",
                validate=r"^(\d{4}-\d{2}-\d{2})?$",
            ),
            "Careers": st.column_config.LinkColumn(
                "Careers",
                display_text="Open",
            ),
            "_firm_id": None,
        },
        key=editor_key,
    )
