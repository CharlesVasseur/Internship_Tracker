"""Read-only combined view of upcoming firm actions and opportunity deadlines."""

from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
import sqlite3

from tracker.db import connect, init_db
from tracker.queries import (
    get_db_path,
    list_next_actions,
    list_opportunity_deadlines,
)


TODO_OPEN_KEY = "todo_open_button"
TODO_ROWS_KEY = "todo_rows"


def build_todo_rows(
    actions: Mapping[str, Sequence[Mapping[str, object]]],
    opportunities: Mapping[str, Sequence[Mapping[str, object]]],
) -> list[dict[str, object]]:
    """Combine the existing query groups in the display order for To do."""
    rows = []
    groups = (
        ("Overdue", "overdue", None),
        ("Today", "today", None),
        ("Next 7 days", "upcoming", None),
        ("Deadlines (14 days)", None, "soon"),
        ("Deadline passed", None, "passed"),
        ("No date", "no_date", None),
        ("Unreadable date", "unreadable", "unreadable"),
    )
    for label, action_key, deadline_key in groups:
        if action_key is not None:
            for item in actions.get(action_key, ()):
                action_text = item.get("next_action")
                what = (
                    action_text
                    if isinstance(action_text, str) and action_text.strip()
                    else "(no text)"
                )
                action_date = item.get("next_action_date")
                rows.append(
                    {
                        "When": label,
                        "Firm": item["firm_name"],
                        "What": what,
                        "Date": (
                            str(action_date) if action_date is not None else ""
                        ),
                        "Open": "Open",
                        "_firm_id": item["firm_id"],
                    }
                )
        if deadline_key is not None:
            for item in opportunities.get(deadline_key, ()):
                rows.append(
                    {
                        "When": label,
                        "Firm": item["firm_name"],
                        "What": f"Deadline: {item['title']}",
                        "Date": (
                            str(item["deadline"])
                            if item.get("deadline") is not None
                            else ""
                        ),
                        "Open": "Open",
                        "_firm_id": item["firm_id"],
                    }
                )
    return rows


def render_todo_page() -> None:
    """Render the combined actions and deadlines table."""
    import streamlit as st

    db_path = get_db_path()
    if not Path(db_path).is_file():
        st.error(f"Database not found: {db_path}")
        return

    try:
        init_db(db_path)
    except (sqlite3.Error, RuntimeError) as error:
        st.error(f"Database problem: {error}")
        return

    connection = None
    try:
        connection = connect(db_path)
        today = date.today().isoformat()
        actions = list_next_actions(connection, today)
        opportunities = list_opportunity_deadlines(connection, today)
        rows = build_todo_rows(actions, opportunities)
    except sqlite3.Error as error:
        st.error(f"Database error: {error}")
        return
    finally:
        if connection is not None:
            connection.close()

    st.session_state[TODO_ROWS_KEY] = rows
    if not rows:
        st.info("Nothing planned. Set a next action on a firm.")
        return

    st.dataframe(
        rows,
        width="stretch",
        height="content",
        hide_index=True,
        column_order=["When", "Firm", "What", "Date", "Open"],
        column_config={
            "Open": st.column_config.ButtonColumn(
                "Open",
                key=TODO_OPEN_KEY,
            ),
            "_firm_id": None,
        },
    )


if __name__ == "__main__":
    render_todo_page()
