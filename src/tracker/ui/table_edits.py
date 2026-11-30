"""Apply editable Firms table values through the application service."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
import sqlite3
from typing import Literal, TypedDict

from tracker.queries import list_applications
from tracker.service import save_application


EDITABLE_COLUMNS = ("Stage", "Next action", "Due")


class TableEditMessage(TypedDict):
    """A user-visible result from one table edit."""

    kind: Literal["success", "error"]
    text: str


def _row_position(value: object) -> int | None:
    """Parse an editor row position without accepting booleans or fractions."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _same_cell_value(column: str, value: object, original: object) -> bool:
    """Treat empty text and a missing editor value as the same blank cell."""
    if column in {"Next action", "Due"}:
        return (value or "") == (original or "")
    return value == original


def apply_table_edits(
    conn: sqlite3.Connection,
    snapshot: Sequence[Mapping[str, object]],
    edited_rows: Mapping[object, object],
    today: str | date,
) -> list[TableEditMessage]:
    """Save edits using the captured row mapping and current application values."""
    messages: list[TableEditMessage] = []

    for position_value, row_edits in edited_rows.items():
        position = _row_position(position_value)
        if position is None or position < 0 or position >= len(snapshot):
            messages.append(
                {
                    "kind": "error",
                    "text": f"Row position {position_value!r} is outside the displayed rows.",
                }
            )
            continue

        row = snapshot[position]
        firm_name = str(row.get("firm_name") or f"Firm {row.get('firm_id', '')}")
        if not isinstance(row_edits, Mapping):
            messages.append(
                {"kind": "error", "text": f"{firm_name}: invalid edited values."}
            )
            continue

        changes = {
            column: row_edits[column]
            for column in EDITABLE_COLUMNS
            if column in row_edits
            and not _same_cell_value(column, row_edits[column], row.get(column))
        }
        if not changes:
            continue

        application_count = row.get("n_applications", 0)
        if application_count > 1:
            messages.append(
                {
                    "kind": "error",
                    "text": (
                        f"{firm_name}: {application_count} applications, "
                        "edit them in the firm view"
                    ),
                }
            )
            continue

        application_id = row.get("application_id")
        if application_id is None:
            messages.append(
                {
                    "kind": "error",
                    "text": f"{firm_name}: no application to edit.",
                }
            )
            continue

        try:
            current = next(
                (
                    application
                    for application in list_applications(conn, int(row["firm_id"]))
                    if application["id"] == application_id
                ),
                None,
            )
            if current is None:
                raise LookupError(f"unknown application id: {application_id}")

            stage = changes.get("Stage", current["stage"])
            next_action = changes.get("Next action", current["next_action"])
            next_action_date = changes.get("Due", current["next_action_date"])
            if next_action_date == "":
                next_action_date = None

            save_application(
                conn,
                application_id,
                stage=stage,
                on_date=today,
                next_action=next_action,
                next_action_date=next_action_date,
                notes=current["notes"],
            )
        except (ValueError, LookupError, sqlite3.Error) as error:
            messages.append(
                {"kind": "error", "text": f"{firm_name}: {error}"}
            )
        else:
            messages.append(
                {"kind": "success", "text": f"{firm_name}: application saved."}
            )

    return messages
