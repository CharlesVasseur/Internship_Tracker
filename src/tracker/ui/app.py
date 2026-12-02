from datetime import datetime
import os
from pathlib import Path
import sqlite3

import streamlit as st

from tracker.check_all import (
    CheckAllPlan,
    header_state,
    plan_check_all,
    run_check_all,
)
from tracker.db import connect, init_db
from tracker.queries import get_db_path
from tracker.ui.firms_list import (
    FIRMS_VIEW_KEY,
    SELECTED_FIRM_ID_KEY,
    firm_id_for_row,
)
from tracker.ui.monitoring_page import (
    MONITORING_OPEN_KEY,
    MONITORING_ROWS_KEY,
)
from tracker.ui.page_origins import FIRMS_ORIGIN_PAGE_KEY
from tracker.ui.todo_page import (
    TODO_OPEN_KEY,
    TODO_ROWS_KEY,
)


CHECK_ALL_CONFIRM_KEY = "check_all_confirmed"
CHECK_ALL_RESULTS_KEY = "check_all_results"


@st.dialog("Confirm automated checks", dismissible=False)
def confirm_check_all_dialog(
    eligible_firms: list[dict],
    contact_present: bool,
) -> None:
    """Ask before running checks for the firms currently eligible."""
    st.write("Eligible firms:")
    for firm in eligible_firms:
        st.write(str(firm["name"] or ""))
    st.caption(
        "A check of the one supported site typically takes about 8 requests. "
        "The code allows at most 30 API list pages by default, plus the "
        "listing request and robots.txt (32 request targets before retries "
        "or redirects). A retryable failed request may be retried up to "
        "twice, and redirects can add requests, so there is no fixed "
        "total-request cap. The page limit is stored in each source "
        "configuration."
    )
    st.write(
        "Contact address set: "
        f"{'yes' if contact_present else 'no'}"
    )
    confirm_column, cancel_column = st.columns(2)
    if confirm_column.button("Confirm", key="confirm_check_all"):
        st.session_state[CHECK_ALL_CONFIRM_KEY] = [
            firm["firm_id"] for firm in eligible_firms
        ]
        st.rerun()
    if cancel_column.button("Cancel", key="cancel_check_all"):
        st.rerun()


st.set_page_config(
    page_title="Internship Tracker",
    layout="wide",
)

st.markdown(
    """
    <style>
    .stMainBlockContainer { padding-left: 1rem; padding-right: 1rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

firms_page = st.Page(
    "firms_page.py",
    title="Firms",
    icon=":material/business:",
    default=True,
)
todo_page = st.Page(
    "todo_page.py",
    title="To do",
    icon=":material/checklist:",
)
monitoring_page = st.Page(
    "monitoring_page.py",
    title="Monitoring",
    icon=":material/monitoring:",
    visibility="hidden",
)
about_page = st.Page(
    "about_page.py",
    title="About",
    icon=":material/info:",
    visibility="hidden",
)

navigation = st.navigation(
    [firms_page, todo_page, monitoring_page, about_page],
    position="top",
)

db_path = get_db_path()
database_name = Path(db_path).name
database_mark = (
    " · :orange[DEMO]" if database_name.casefold() == "demo.db" else ""
)
check_plan = CheckAllPlan([], [], 0)
database_error = None
if Path(db_path).is_file():
    check_connection = None
    try:
        init_db(db_path)
        check_connection = connect(db_path)
        check_plan = plan_check_all(check_connection, datetime.now())
    except (sqlite3.Error, RuntimeError) as error:
        database_error = str(error)
    finally:
        if check_connection is not None:
            check_connection.close()
else:
    database_error = f"Database not found: {db_path}"

contact_present = bool(os.environ.get("TRACKER_CONTACT", "").strip())
check_enabled, check_caption, check_reason = header_state(
    check_plan,
    database_name,
    contact_present,
)

header_left, header_right = st.columns(
    [5, 2],
    vertical_alignment="center",
)
header_left.caption(f"Database: {database_name}{database_mark}")

with header_right:
    with st.container(
        horizontal=True,
        horizontal_alignment="right",
        vertical_alignment="center",
    ):
        if st.button(
            "⟳ Check automated firms",
            disabled=not check_enabled,
            help=check_reason,
            key="check_automated_firms",
        ):
            confirm_check_all_dialog(
                check_plan.eligible_firms,
                contact_present,
            )
        st.caption(check_caption)
        with st.popover("☰", help="More pages"):
            st.page_link(monitoring_page, label="Monitoring")
            st.page_link(about_page, label="About")

if database_error is not None:
    st.error(f"Could not load check status: {database_error}")

confirmed_firm_ids = st.session_state.pop(CHECK_ALL_CONFIRM_KEY, None)
if confirmed_firm_ids is not None:
    if database_error is not None:
        st.error(f"Could not run checks: {database_error}")
    else:
        check_connection = None
        try:
            check_connection = connect(db_path)
            current_plan = plan_check_all(check_connection, datetime.now())
            current_enabled, _, current_reason = header_state(
                current_plan,
                database_name,
                bool(os.environ.get("TRACKER_CONTACT", "").strip()),
            )
            if not current_enabled:
                st.error(f"Checks are no longer available: {current_reason}")
            else:
                confirmed_ids = set(confirmed_firm_ids)
                confirmed_firms = [
                    firm
                    for firm in current_plan.eligible_firms
                    if firm["firm_id"] in confirmed_ids
                ]
                if not confirmed_firms:
                    st.error(
                        "None of the confirmed firms is still eligible; "
                        "no checks were run."
                    )
                else:
                    confirmed_plan = CheckAllPlan(
                        confirmed_firms,
                        [],
                        current_plan.automated_count,
                    )
                    with st.status(
                        "Checking automated firms...",
                        expanded=True,
                    ) as status:
                        check_results = run_check_all(
                            check_connection,
                            confirmed_plan,
                        )
                        for result in check_results:
                            status.write(
                                f"{result['name']}: {result['kind']} - "
                                f"{result['message']}"
                            )
                    st.session_state[CHECK_ALL_RESULTS_KEY] = check_results
        except sqlite3.Error as error:
            st.error(f"Could not run checks: {error}")
        finally:
            if check_connection is not None:
                check_connection.close()

check_results = st.session_state.get(CHECK_ALL_RESULTS_KEY)
if check_results is not None:
    st.dataframe(
        [
            {
                "Firm": result["name"],
                "Result": result["kind"],
                "Details": result["message"],
            }
            for result in check_results
        ],
        hide_index=True,
    )
    if st.button("Hide results", key="hide_check_all_results"):
        st.session_state.pop(CHECK_ALL_RESULTS_KEY, None)
        st.rerun()

for open_key, rows_key, origin in (
    (TODO_OPEN_KEY, TODO_ROWS_KEY, "todo"),
    (MONITORING_OPEN_KEY, MONITORING_ROWS_KEY, "monitoring"),
):
    click = st.session_state.pop(open_key, None)
    if click is None:
        continue
    position = click.get("row") if isinstance(click, dict) else None
    firm_id = (
        firm_id_for_row(st.session_state.get(rows_key, []), position)
        if isinstance(position, int) and not isinstance(position, bool)
        else None
    )
    if firm_id is None:
        st.error("Could not open the selected firm.")
        continue
    st.session_state[FIRMS_ORIGIN_PAGE_KEY] = origin
    st.session_state[SELECTED_FIRM_ID_KEY] = firm_id
    st.session_state[FIRMS_VIEW_KEY] = "detail"
    st.switch_page(firms_page)

navigation.run()
