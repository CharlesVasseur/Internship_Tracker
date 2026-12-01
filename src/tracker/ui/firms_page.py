"""Firms landing page and database-backed detail switch."""

from pathlib import Path
import sqlite3

import streamlit as st

from tracker.db import connect, init_db
from tracker.queries import get_db_path
from tracker.ui.firm_view import render_firm_view
from tracker.ui.firms_list import (
    FIRMS_VIEW_KEY,
    SELECTED_FIRM_ID_KEY,
    render_firms_list,
)


def render_firms_page() -> None:
    """Render the firms list or the selected firm's detail view."""
    db_path = get_db_path()
    if not Path(db_path).is_file():
        st.error(
            f"Database not found: {db_path}\n\n"
            "Import the workbook with:\n"
            f"python scripts/import_excel.py --xlsx <xlsx> --db <db_path>"
        )
        st.stop()

    try:
        init_db(db_path)
    except (sqlite3.Error, RuntimeError) as error:
        st.error(f"Database problem: {error}")
        st.stop()

    connection = None
    try:
        connection = connect(db_path)
        if st.session_state.get(FIRMS_VIEW_KEY) != "detail":
            render_firms_list(connection)
            return

        selected_firm_id = st.session_state.get(SELECTED_FIRM_ID_KEY)
        if not isinstance(selected_firm_id, int) or isinstance(
            selected_firm_id,
            bool,
        ):
            st.error("The selected firm ID is invalid.")
            if st.button("Back", key="back_to_firms_list"):
                st.session_state[FIRMS_VIEW_KEY] = "list"
                st.session_state.pop(SELECTED_FIRM_ID_KEY, None)
                st.rerun()
            return

        render_firm_view(connection, selected_firm_id)
    except sqlite3.Error as error:
        st.error(f"Database error: {error}")
    finally:
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    render_firms_page()
