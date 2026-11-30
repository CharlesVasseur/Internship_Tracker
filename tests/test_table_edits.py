"""Offline tests for editable Firms table values."""

from datetime import date
import importlib.util
from pathlib import Path
import shutil

import pytest

from tracker.db import connect
from tracker.models import ACTIVITY_STAGE_CHANGE, APPLICATION_STAGES
from tracker.queries import get_firm, list_applications, list_firms
from tracker.ui import table_edits
from tracker.ui.table_edits import apply_table_edits


ROOT = Path(__file__).resolve().parent.parent
DEMO_SCRIPT_PATH = ROOT / "scripts" / "make_demo_db.py"
DEMO_SPEC = importlib.util.spec_from_file_location(
    "make_demo_db_table_edits_test",
    DEMO_SCRIPT_PATH,
)
assert DEMO_SPEC is not None and DEMO_SPEC.loader is not None
DEMO_SCRIPT = importlib.util.module_from_spec(DEMO_SPEC)
DEMO_SPEC.loader.exec_module(DEMO_SCRIPT)
TODAY = date(2026, 11, 30)


@pytest.fixture(scope="module")
def demo_database(tmp_path_factory):
    """Build one synthetic base database for isolated test copies."""
    database = tmp_path_factory.mktemp("table-edit-base") / "demo.sqlite"
    DEMO_SCRIPT.build_demo_db(database, TODAY)
    return database


@pytest.fixture
def database_path(tmp_path, demo_database):
    """Give each test an independent copy of the demo database."""
    database = tmp_path / "demo.sqlite"
    shutil.copyfile(demo_database, database)
    return database


def _snapshot(conn, firm_id):
    """Capture one firm's application mapping and original editable values."""
    firm = get_firm(conn, firm_id)
    applications = list_applications(conn, firm_id)
    latest = applications[0] if applications else {}
    return {
        "firm_id": firm_id,
        "firm_name": firm["name"],
        "application_id": latest.get("id"),
        "n_applications": len(applications),
        "Stage": latest.get("stage") or "",
        "Next action": latest.get("next_action") or "",
        "Due": latest.get("next_action_date") or "",
    }


def _table_snapshot(conn):
    """Read every application database table in a stable order."""
    names = [
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    return {
        name: tuple(
            tuple(row)
            for row in conn.execute(f'SELECT * FROM "{name}" ORDER BY rowid')
        )
        for name in names
    }


def _apply(database_path, snapshot, edited_rows):
    """Apply edits with a fresh connection and the fixed test date."""
    conn = connect(database_path)
    try:
        return apply_table_edits(conn, snapshot, edited_rows, TODAY)
    finally:
        conn.close()


def test_stage_edit_updates_stage_and_logs_exactly_one_stage_change(database_path):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)
        before_count = conn.execute(
            "SELECT COUNT(*) FROM activities "
            "WHERE application_id = ? AND type = ?",
            (original["application_id"], ACTIVITY_STAGE_CHANGE),
        ).fetchone()[0]
    new_stage = next(stage for stage in APPLICATION_STAGES if stage != original["Stage"])

    messages = _apply(database_path, [original], {0: {"Stage": new_stage}})

    with connect(database_path) as conn:
        application = list_applications(conn, 2)[0]
        stage_changes = conn.execute(
            "SELECT type, date FROM activities "
            "WHERE application_id = ? AND type = ? ORDER BY id DESC LIMIT 1",
            (original["application_id"], ACTIVITY_STAGE_CHANGE),
        ).fetchall()
        after_count = conn.execute(
            "SELECT COUNT(*) FROM activities "
            "WHERE application_id = ? AND type = ?",
            (original["application_id"], ACTIVITY_STAGE_CHANGE),
        ).fetchone()[0]
    assert (
        messages[0]["kind"],
        application["stage"],
        after_count - before_count,
        stage_changes[0]["date"],
    ) == ("success", new_stage, 1, TODAY.isoformat())


def test_next_action_edit_does_not_log_a_stage_change(database_path):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)
        before_count = conn.execute(
            "SELECT COUNT(*) FROM activities "
            "WHERE application_id = ? AND type = ?",
            (original["application_id"], ACTIVITY_STAGE_CHANGE),
        ).fetchone()[0]

    messages = _apply(
        database_path,
        [original],
        {0: {"Next action": "Send a synthetic follow-up"}},
    )

    with connect(database_path) as conn:
        application = list_applications(conn, 2)[0]
        stage_changes = conn.execute(
            "SELECT COUNT(*) FROM activities "
            "WHERE application_id = ? AND type = ?",
            (original["application_id"], ACTIVITY_STAGE_CHANGE),
        ).fetchone()[0]
    assert (
        messages[0]["kind"],
        application["next_action"],
        stage_changes == before_count,
    ) == ("success", "Send a synthetic follow-up", True)


def test_one_service_call_uses_current_values_for_unedited_fields(
    database_path,
    monkeypatch,
):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)
        conn.execute(
            "UPDATE applications SET next_action_date = ?, notes = ? WHERE id = ?",
            ("2026-12-20", "Current synthetic note.", original["application_id"]),
        )
        current = list_applications(conn, 2)[0]
        calls = []
        real_save_application = table_edits.save_application

        def record_service_call(*args, **kwargs):
            calls.append((args, kwargs))
            return real_save_application(*args, **kwargs)

        monkeypatch.setattr(table_edits, "save_application", record_service_call)
        messages = apply_table_edits(
            conn,
            [original],
            {0: {"Next action": "Changed through the editor"}},
            TODAY,
        )

    assert (
        messages[0]["kind"],
        len(calls),
        calls[0][1],
    ) == (
        "success",
        1,
        {
            "stage": current["stage"],
            "on_date": TODAY,
            "next_action": "Changed through the editor",
            "next_action_date": current["next_action_date"],
            "notes": current["notes"],
        },
    )


def test_due_edit_sets_the_next_action_date(database_path):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)

    messages = _apply(database_path, [original], {0: {"Due": "2026-12-15"}})

    with connect(database_path) as conn:
        application = list_applications(conn, 2)[0]
    assert (messages[0]["kind"], application["next_action_date"]) == (
        "success",
        "2026-12-15",
    )


def test_empty_due_clears_the_next_action_date(database_path):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)
        assert original["Due"]

    messages = _apply(database_path, [original], {0: {"Due": ""}})

    with connect(database_path) as conn:
        application = list_applications(conn, 2)[0]
    assert (messages[0]["kind"], application["next_action_date"]) == (
        "success",
        None,
    )


def test_invalid_date_is_reported_without_database_changes(database_path):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)
        before = _table_snapshot(conn)

    messages = _apply(database_path, [original], {0: {"Due": "2026-02-30"}})

    with connect(database_path) as conn:
        after = _table_snapshot(conn)
    assert (
        messages[0]["kind"],
        "next_action_date must be YYYY-MM-DD" in messages[0]["text"],
        before == after,
    ) == ("error", True, True)


def test_invalid_stage_is_reported_without_database_changes(database_path):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)
        before = _table_snapshot(conn)

    messages = _apply(database_path, [original], {0: {"Stage": "Not a stage"}})

    with connect(database_path) as conn:
        after = _table_snapshot(conn)
    assert (
        messages[0]["kind"],
        "invalid application stage: Not a stage" in messages[0]["text"],
        before == after,
    ) == ("error", True, True)


def test_firm_with_two_applications_is_refused_without_changes(database_path):
    with connect(database_path) as conn:
        original = _snapshot(conn, 1)
        before = _table_snapshot(conn)

    messages = _apply(database_path, [original], {0: {"Next action": "Changed"}})

    with connect(database_path) as conn:
        after = _table_snapshot(conn)
    assert (
        messages[0]["kind"],
        messages[0]["text"],
        before == after,
    ) == (
        "error",
        "Example Firm 01: 2 applications, edit them in the firm view",
        True,
    )


def test_out_of_range_position_returns_error_without_changes(database_path):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)
        before = _table_snapshot(conn)

    messages = _apply(database_path, [original], {1: {"Stage": "Applied"}})

    with connect(database_path) as conn:
        after = _table_snapshot(conn)
    assert (
        messages[0]["kind"],
        "outside the displayed rows" in messages[0]["text"],
        before == after,
    ) == ("error", True, True)


def test_value_equal_to_original_is_dropped_without_a_write(database_path):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)
        before = _table_snapshot(conn)

    messages = _apply(
        database_path,
        [original],
        {0: {"Stage": original["Stage"]}},
    )

    with connect(database_path) as conn:
        after = _table_snapshot(conn)
    assert (messages, before == after) == ([], True)


def test_unknown_editor_columns_are_ignored_without_a_write(database_path):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)
        before = _table_snapshot(conn)

    messages = _apply(
        database_path,
        [original],
        {0: {"Unknown column": "ignored"}},
    )

    with connect(database_path) as conn:
        after = _table_snapshot(conn)
    assert (messages, before == after) == ([], True)


def test_position_uses_snapshot_after_live_firm_order_changes(database_path):
    with connect(database_path) as conn:
        snapshot = [_snapshot(conn, 2), _snapshot(conn, 3)]
        conn.execute("UPDATE firms SET priority = 'P4' WHERE id = 2")
        conn.execute("UPDATE firms SET priority = 'P1' WHERE id = 3")
        live_rows = list_firms(conn)
        assert live_rows[0]["firm_id"] != snapshot[0]["firm_id"]

    messages = _apply(
        database_path,
        snapshot,
        {0: {"Next action": "Edit the snapshotted firm"}},
    )

    with connect(database_path) as conn:
        target = list_applications(conn, 2)[0]
        other = list_applications(conn, 3)[0]
    assert (
        messages[0]["kind"],
        target["next_action"],
        other["next_action"] == "Edit the snapshotted firm",
    ) == ("success", "Edit the snapshotted firm", False)


def test_one_failing_row_does_not_stop_later_rows(database_path):
    with connect(database_path) as conn:
        snapshot = [_snapshot(conn, 2), _snapshot(conn, 3)]

    messages = _apply(
        database_path,
        snapshot,
        {
            0: {"Stage": "Not a stage"},
            1: {"Next action": "Second row succeeds"},
        },
    )

    with connect(database_path) as conn:
        second_application = list_applications(conn, 3)[0]
    assert (
        [message["kind"] for message in messages],
        second_application["next_action"],
    ) == (["error", "success"], "Second row succeeds")


@pytest.mark.parametrize("position", [0, "0"])
def test_integer_and_string_positions_are_supported(database_path, position):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)
    value = f"Position {position}"

    messages = _apply(
        database_path,
        [original],
        {position: {"Next action": value}},
    )

    with connect(database_path) as conn:
        application = list_applications(conn, 2)[0]
    assert (messages[0]["kind"], application["next_action"]) == ("success", value)


def test_edit_changes_only_application_and_activity_tables(database_path):
    with connect(database_path) as conn:
        original = _snapshot(conn, 2)
        before = _table_snapshot(conn)

    messages = _apply(database_path, [original], {0: {"Stage": "Contacted"}})

    with connect(database_path) as conn:
        after = _table_snapshot(conn)
    changed_tables = {
        table for table in before if before[table] != after[table]
    }
    assert (messages[0]["kind"], changed_tables) == (
        "success",
        {"applications", "activities"},
    )
