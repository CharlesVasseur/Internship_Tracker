"""Offline tests for setting several opportunity states."""

import pytest

from tracker.adapters.base import AdapterResult, Listing
from tracker.checks import apply_check_result
from tracker.service import (
    add_manual_opportunity,
    set_opportunities_state,
)
from test_service import seed_database


def insert_opportunity(connection, firm_id, title, state="Open"):
    cursor = connection.execute(
        """
        INSERT INTO opportunities (firm_id, fingerprint, title, state)
        VALUES (?, ?, ?, ?)
        """,
        (firm_id, f"test:{title}", title, state),
    )
    return cursor.lastrowid


def test_bulk_state_changes_several_opportunities(tmp_path):
    connection, firm_id, _, _, _ = seed_database(tmp_path)
    try:
        first_id = insert_opportunity(connection, firm_id, "Example role one")
        second_id = insert_opportunity(connection, firm_id, "Example role two")

        changed = set_opportunities_state(
            connection,
            [first_id, second_id],
            "Closed",
        )

        states = [
            row["state"]
            for row in connection.execute(
                "SELECT state FROM opportunities WHERE id IN (?, ?) ORDER BY id",
                (first_id, second_id),
            )
        ]
        assert changed == 2 and states == ["Closed", "Closed"]
    finally:
        connection.close()


def test_bulk_state_count_excludes_rows_already_in_target_state(tmp_path):
    connection, firm_id, _, _, _ = seed_database(tmp_path)
    try:
        first_id = insert_opportunity(connection, firm_id, "Example role one")
        second_id = insert_opportunity(
            connection,
            firm_id,
            "Example role two",
            state="Closed",
        )

        assert set_opportunities_state(
            connection,
            [first_id, second_id],
            "Closed",
        ) == 1
    finally:
        connection.close()


def test_bulk_state_invalid_state_changes_nothing(tmp_path):
    connection, firm_id, _, _, _ = seed_database(tmp_path)
    try:
        opportunity_id = insert_opportunity(
            connection,
            firm_id,
            "Example role",
            state="Open",
        )

        with pytest.raises(ValueError):
            set_opportunities_state(connection, [opportunity_id], "Unknown")

        state = connection.execute(
            "SELECT state FROM opportunities WHERE id = ?",
            (opportunity_id,),
        ).fetchone()["state"]
        assert state == "Open"
    finally:
        connection.close()


def test_bulk_state_rejects_empty_ids(tmp_path):
    connection, _, _, _, _ = seed_database(tmp_path)
    try:
        with pytest.raises(ValueError):
            set_opportunities_state(connection, [], "Closed")
    finally:
        connection.close()


def test_bulk_state_unknown_id_is_atomic(tmp_path):
    connection, firm_id, _, _, _ = seed_database(tmp_path)
    try:
        first_id = insert_opportunity(connection, firm_id, "Example role one")
        second_id = insert_opportunity(connection, firm_id, "Example role two")

        with pytest.raises(LookupError, match=str(first_id)):
            set_opportunities_state(
                connection,
                [first_id, -1],
                "Closed",
            )

        states = [
            row["state"]
            for row in connection.execute(
                "SELECT state FROM opportunities WHERE id IN (?, ?) ORDER BY id",
                (first_id, second_id),
            )
        ]
        assert states == ["Open", "Open"]
    finally:
        connection.close()


@pytest.mark.parametrize("invalid_id", ["1", True])
def test_bulk_state_rejects_non_integer_and_boolean_ids(tmp_path, invalid_id):
    connection, firm_id, _, _, _ = seed_database(tmp_path)
    try:
        with pytest.raises(ValueError):
            set_opportunities_state(connection, [invalid_id], "Closed")
    finally:
        connection.close()


def test_bulk_state_collapses_duplicate_ids(tmp_path):
    connection, firm_id, _, _, _ = seed_database(tmp_path)
    try:
        opportunity_id = insert_opportunity(
            connection,
            firm_id,
            "Example role",
        )

        assert set_opportunities_state(
            connection,
            [opportunity_id, opportunity_id],
            "Closed",
        ) == 1
    finally:
        connection.close()


def test_bulk_state_leaves_unselected_opportunities_untouched(tmp_path):
    connection, firm_id, _, _, _ = seed_database(tmp_path)
    try:
        selected_id = insert_opportunity(
            connection,
            firm_id,
            "Example selected",
        )
        other_id = insert_opportunity(
            connection,
            firm_id,
            "Example unselected",
            state="Needs review",
        )

        set_opportunities_state(connection, [selected_id], "Closed")

        assert connection.execute(
            "SELECT state FROM opportunities WHERE id = ?",
            (other_id,),
        ).fetchone()["state"] == "Needs review"
    finally:
        connection.close()


def test_bulk_state_can_change_manual_opportunities(tmp_path):
    connection, firm_id, _, _, _ = seed_database(tmp_path)
    try:
        opportunity_id = add_manual_opportunity(
            connection,
            firm_id,
            "Example manual opportunity",
            state="Open",
        )

        assert set_opportunities_state(
            connection,
            [opportunity_id],
            "Upcoming",
        ) == 1
    finally:
        connection.close()


def test_bulk_state_does_not_change_checks_or_activities(tmp_path):
    connection, firm_id, _, _, _ = seed_database(tmp_path)
    try:
        opportunity_id = insert_opportunity(
            connection,
            firm_id,
            "Example role",
        )
        before = (
            connection.execute("SELECT COUNT(*) FROM checks").fetchone()[0],
            connection.execute("SELECT COUNT(*) FROM activities").fetchone()[0],
        )

        set_opportunities_state(connection, [opportunity_id], "Closed")

        after = (
            connection.execute("SELECT COUNT(*) FROM checks").fetchone()[0],
            connection.execute("SELECT COUNT(*) FROM activities").fetchone()[0],
        )
        assert after == before
    finally:
        connection.close()


def test_bulk_no_match_survives_later_check_result(tmp_path):
    connection, firm_id, _, _, _ = seed_database(tmp_path)
    listing = Listing(
        source_job_id="example-job-1",
        title="Example Actuarial Intern",
        location_raw="Example City",
        url="https://example.test/jobs/1",
        posted_date=None,
        description="Synthetic listing",
        language="en",
    )
    result = AdapterResult(
        "ok",
        (listing,),
        ("Synthetic evidence",),
        None,
        200,
    )
    try:
        apply_check_result(
            connection,
            firm_id,
            result,
            started_at="2026-11-20T10:00:00",
            finished_at="2026-11-20T10:01:00",
        )
        opportunity_id = connection.execute(
            "SELECT id FROM opportunities WHERE source_job_id = ?",
            ("example-job-1",),
        ).fetchone()["id"]
        set_opportunities_state(connection, [opportunity_id], "No match")

        apply_check_result(
            connection,
            firm_id,
            result,
            started_at="2026-11-21T10:00:00",
            finished_at="2026-11-21T10:01:00",
        )

        assert connection.execute(
            "SELECT state FROM opportunities WHERE id = ?",
            (opportunity_id,),
        ).fetchone()["state"] == "No match"
    finally:
        connection.close()
