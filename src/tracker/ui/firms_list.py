"""Read-only Firms landing page helpers and renderer."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import sqlite3

from tracker.opportunity_filter import normalize_text
from tracker.queries import (
    count_review_opportunities_by_firm,
    get_filter_options,
    list_firm_application_details,
    list_firms,
    list_latest_check_results,
)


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
TABLE_KEY = "firms_landing_table"
OPEN_BUTTON_KEY = "firms_open_button"
FIRMS_VIEW_KEY = "firms_view"
SELECTED_FIRM_ID_KEY = "selected_firm_id"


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
        if firm.get("n_applications", 0) > 1 and stage:
            stage = f"{stage} ({firm['n_applications']} applications)"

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
    """Render the filterable read-only Firms landing table."""
    import streamlit as st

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

    country_column, priority_column, stage_column, search_column = st.columns(4)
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

    employers = {
        firm["employer_key"]
        for firm in all_firms
        if firm.get("employer_key") is not None
    }
    st.caption(
        f"{len(all_firms)} firms · {len(employers)} employers · "
        f"showing {len(rows)}"
    )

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

    st.dataframe(
        rows,
        width="stretch",
        height="content",
        hide_index=True,
        column_order=FIRM_COLUMNS,
        column_config={
            "Open": st.column_config.ButtonColumn(
                "Open",
                key=OPEN_BUTTON_KEY,
            ),
            "Careers": st.column_config.LinkColumn(
                "Careers",
                display_text="Open",
            ),
        },
        key=TABLE_KEY,
    )
