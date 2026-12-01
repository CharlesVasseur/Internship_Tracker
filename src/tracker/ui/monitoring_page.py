"""Read-only overview of firms configured for automatic checks."""

from collections.abc import Mapping, Sequence
from pathlib import Path
import sqlite3

import streamlit as st

from tracker.db import connect, init_db
from tracker.monitor import load_monitoring_config
from tracker.queries import (
    get_db_path,
    list_firms,
    list_latest_check_results,
)


MONITORING_OPEN_KEY = "monitoring_open_button"
MONITORING_ROWS_KEY = "monitoring_rows"


def build_monitoring_rows(
    firms: Sequence[Mapping[str, object]],
    latest_checks: Mapping[int, Mapping[str, object]],
) -> tuple[list[dict[str, object]], int]:
    """Build automated-firm rows and count the firms left in manual mode."""
    rows = []
    manual_count = 0
    for firm in firms:
        if firm.get("monitoring") != "automated":
            manual_count += 1
            continue

        firm_id = firm["firm_id"]
        if not isinstance(firm_id, int) or isinstance(firm_id, bool):
            raise ValueError("automated firm ID is invalid")
        config = load_monitoring_config(firm.get("source_config"))
        check = latest_checks.get(firm_id, {})
        checked_at = check.get("checked_at")
        result = check.get("result")
        rows.append(
            {
                "Firm": firm.get("name") or "",
                "Country": firm.get("country") or "",
                "Last check": str(checked_at) if checked_at else "Never",
                "Result": str(result) if result else "—",
                "Terms reading": config["terms"]["reading"],
                "Open": "Open",
                "_firm_id": firm_id,
            }
        )
    return rows, manual_count


def render_monitoring_page() -> None:
    """Render the read-only list of automated firms."""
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
        monitoring_by_firm = {
            row["firm_id"]: dict(row)
            for row in connection.execute(
                """
                SELECT id AS firm_id, monitoring, source_config
                FROM firms
                """
            )
        }
        firms = [
            {**firm, **monitoring_by_firm[firm["firm_id"]]}
            for firm in list_firms(connection)
        ]
        latest_checks = {
            check["firm_id"]: check
            for check in list_latest_check_results(connection)
        }
        rows, manual_count = build_monitoring_rows(firms, latest_checks)
    except (sqlite3.Error, ValueError) as error:
        st.error(f"Could not load monitoring data: {error}")
        return
    finally:
        if connection is not None:
            connection.close()

    st.session_state[MONITORING_ROWS_KEY] = rows
    st.caption(f"{manual_count} manual firms")
    if not rows:
        st.info("No automated firm yet.")
        return

    st.dataframe(
        rows,
        width="stretch",
        height="content",
        hide_index=True,
        column_order=[
            "Firm",
            "Country",
            "Last check",
            "Result",
            "Terms reading",
            "Open",
        ],
        column_config={
            "Open": st.column_config.ButtonColumn(
                "Open",
                key=MONITORING_OPEN_KEY,
            ),
            "_firm_id": None,
        },
    )


if __name__ == "__main__":
    render_monitoring_page()
