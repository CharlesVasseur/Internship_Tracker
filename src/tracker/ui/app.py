from pathlib import Path

import streamlit as st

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
from tracker.ui.todo_page import (
    TODO_OPEN_KEY,
    TODO_ROWS_KEY,
)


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

header_left, header_right = st.columns(
    [20, 1],
    vertical_alignment="center",
)
database_name = Path(get_db_path()).name
database_mark = (
    " · :orange[DEMO]" if database_name.casefold() == "demo.db" else ""
)
header_left.caption(f"Database: {database_name}{database_mark}")

with header_right:
    with st.popover("☰", help="More pages"):
        st.page_link(monitoring_page, label="Monitoring")
        st.page_link(about_page, label="About")

for open_key, rows_key in (
    (TODO_OPEN_KEY, TODO_ROWS_KEY),
    (MONITORING_OPEN_KEY, MONITORING_ROWS_KEY),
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
    st.session_state[SELECTED_FIRM_ID_KEY] = firm_id
    st.session_state[FIRMS_VIEW_KEY] = "detail"
    st.switch_page(firms_page)

navigation.run()
