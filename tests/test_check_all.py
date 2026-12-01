"""Offline tests for planning and running confirmed automatic checks."""

from datetime import datetime
import json

import pytest

from tracker.check_all import (
    CheckAllPlan,
    firm_eligibility,
    header_state,
    plan_check_all,
    run_check_all,
)
from tracker.db import connect, init_db
from tracker.monitor import run_live_check
from tracker.queries import list_automated_firms
from tracker.service import MANUAL_CHECK_EVIDENCE


NOW = datetime(2026, 12, 1, 12, 0)
SOURCE_CONFIG = json.dumps(
    {
        "adapter": "paged_cards",
        "list_url": "https://jobs.example.test/list",
        "api_url_template": "https://jobs.example.test/api?page={page}",
        "terms": {
            "url": "https://jobs.example.test/terms",
            "reading": "silent",
            "reviewed_on": "2026-11-20",
        },
    }
)


@pytest.fixture
def database(tmp_path):
    """Create an offline database for cooldown tests."""
    database_path = tmp_path / "tracker.db"
    init_db(database_path)
    connection = connect(database_path)
    yield connection
    connection.close()


def add_firm(connection, name, *, monitoring="automated"):
    """Insert a synthetic firm with automatic monitoring enabled."""
    cursor = connection.execute(
        """
        INSERT INTO firms (profile, name, country, monitoring, source_config)
        VALUES ('default', ?, 'Example Country', ?, ?)
        """,
        (name, monitoring, SOURCE_CONFIG if monitoring == "automated" else None),
    )
    return cursor.lastrowid


def add_check(connection, firm_id, finished_at, *, evidence=None):
    """Insert a stored result with a selected local timestamp."""
    connection.execute(
        """
        INSERT INTO checks (
            firm_id, started_at, finished_at, result, evidence_snippet
        ) VALUES (?, ?, ?, 'ok', ?)
        """,
        (firm_id, finished_at, finished_at, evidence),
    )


def test_firm_eligibility_matches_the_30_minute_rule(database):
    firm_id = add_firm(database, "Example Firm")
    assert firm_eligibility(database, firm_id, NOW) == (True, None)

    add_check(database, firm_id, "2026-12-01T11:50:00")
    assert firm_eligibility(database, firm_id, NOW) == (
        False,
        datetime(2026, 12, 1, 12, 20),
    )

    database.execute("DELETE FROM checks WHERE firm_id = ?", (firm_id,))
    add_check(database, firm_id, "2026-12-01T11:30:00")
    assert firm_eligibility(database, firm_id, NOW) == (True, None)

    database.execute("DELETE FROM checks WHERE firm_id = ?", (firm_id,))
    add_check(database, firm_id, "2026-12-01T11:29:00")
    assert firm_eligibility(database, firm_id, NOW) == (True, None)


def test_firm_eligibility_ignores_manual_checks(database):
    firm_id = add_firm(database, "Example Firm")
    add_check(
        database,
        firm_id,
        "2026-12-01T11:59:00",
        evidence=MANUAL_CHECK_EVIDENCE,
    )

    assert firm_eligibility(database, firm_id, NOW) == (True, None)


def test_plan_check_all_splits_and_sorts_firms(database):
    locked_id = add_firm(database, "Example Locked")
    eligible_id = add_firm(database, "Example Eligible")
    add_check(database, locked_id, "2026-12-01T11:50:00")

    plan = plan_check_all(database, NOW)

    assert [firm["firm_id"] for firm in plan.eligible_firms] == [eligible_id]
    assert [firm["firm_id"] for firm in plan.locked_firms] == [locked_id]
    assert plan.locked_firms[0]["next_at"] == datetime(2026, 12, 1, 12, 20)
    assert plan.automated_count == 2
    assert [firm["firm_id"] for firm in list_automated_firms(database)] == [
        eligible_id,
        locked_id,
    ]


@pytest.mark.parametrize(
    ("plan", "database_name", "contact_present", "expected"),
    [
        (
            CheckAllPlan([], [], 0),
            "demo.db",
            False,
            (False, "Demo database: checks are disabled"),
        ),
        (
            CheckAllPlan([], [], 0),
            "tracker.db",
            False,
            (False, "Set TRACKER_CONTACT to enable checks"),
        ),
        (
            CheckAllPlan([], [], 0),
            "tracker.db",
            True,
            (False, "No automated firm"),
        ),
        (
            CheckAllPlan(
                [],
                [{"next_at": datetime(2026, 12, 1, 14, 5)}],
                1,
            ),
            "tracker.db",
            True,
            (False, "Next check possible at 14:05"),
        ),
        (
            CheckAllPlan(
                [{"name": "Example Firm"}, {"name": "Example Firm 2"}],
                [],
                2,
            ),
            "tracker.db",
            True,
            (True, "2 eligible firms"),
        ),
    ],
)
def test_header_state_branches_in_required_order(
    plan,
    database_name,
    contact_present,
    expected,
):
    enabled, caption, reason = header_state(
        plan,
        database_name,
        contact_present,
    )

    assert (enabled, caption) == expected
    assert reason == expected[1] or reason == (
        "Checks eligible automated firms after you confirm."
    )


def test_run_check_all_continues_and_pauses_between_firms():
    plan = CheckAllPlan(
        [
            {"firm_id": 1, "name": "Example One"},
            {"firm_id": 2, "name": "Example Two"},
            {"firm_id": 3, "name": "Example Three"},
            {"firm_id": 4, "name": "Example Four"},
        ],
        [],
        4,
    )
    kinds = {1: "ok", 2: "failed", 3: "blocked"}
    calls = []
    pauses = []

    def run_one(connection, firm_id):
        calls.append(firm_id)
        if firm_id == 4:
            raise RuntimeError("synthetic run failure")
        return {"kind": kinds[firm_id], "message": f"result {firm_id}"}

    results = run_check_all(
        None,
        plan,
        run_one=run_one,
        sleep=pauses.append,
        pause_seconds=2.5,
    )

    assert calls == [1, 2, 3, 4]
    assert [result["kind"] for result in results] == [
        "ok",
        "failed",
        "blocked",
        "error",
    ]
    assert [result["firm_id"] for result in results] == [1, 2, 3, 4]
    assert results[1]["message"] == "result 2"
    assert results[2]["message"] == "result 3"
    assert "synthetic run failure" in results[3]["message"]
    assert pauses == [2.5, 2.5, 2.5]
    assert all("no openings" not in result["message"] for result in results)


def test_run_check_all_with_no_eligible_firms_does_nothing():
    called = []
    pauses = []
    results = run_check_all(
        None,
        CheckAllPlan([], [], 0),
        run_one=lambda connection, firm_id: called.append(firm_id),
        sleep=pauses.append,
    )

    assert results == []
    assert called == []
    assert pauses == []


def test_default_run_one_is_run_live_check():
    assert run_check_all.__kwdefaults__["run_one"] is run_live_check


def test_run_live_check_reports_missing_contact_without_network(
    database,
    monkeypatch,
):
    firm_id = add_firm(database, "Example Firm")
    monkeypatch.delenv("TRACKER_CONTACT", raising=False)
    monkeypatch.delenv("TRACKER_CACHE_DIR", raising=False)

    result = run_live_check(database, firm_id)

    assert result["kind"] == "error"
    assert result["message"] == (
        "a contact address is required: set TRACKER_CONTACT"
    )
