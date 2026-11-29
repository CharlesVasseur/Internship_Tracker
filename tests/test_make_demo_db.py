"""Offline tests for the synthetic demo database builder."""

from __future__ import annotations

from datetime import date
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
from urllib.parse import urlsplit

import pytest

from tracker.db import SCHEMA_VERSION, connect
from tracker.queries import list_next_actions


ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = ROOT / "scripts" / "make_demo_db.py"
SPEC = importlib.util.spec_from_file_location("make_demo_db", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
DEMO_SCRIPT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DEMO_SCRIPT)

TODAY = date(2026, 11, 29)


def _build(path: Path, today: date = TODAY) -> dict[str, int]:
    return DEMO_SCRIPT.build_demo_db(path, today)


def _database_snapshot(path: Path) -> dict[str, list[tuple]]:
    with connect(path) as conn:
        return {
            table: [
                tuple(row)
                for row in conn.execute(f"SELECT * FROM {table} ORDER BY id")
            ]
            for table in (
                "firms",
                "applications",
                "activities",
                "opportunities",
                "checks",
                "point_events",
            )
        }


def test_build_creates_database_and_returns_summary(tmp_path):
    database = tmp_path / "demo.db"

    summary = _build(database)

    assert database.is_file()
    assert summary == {
        "firms": 14,
        "applications": 15,
        "activities": 14,
        "opportunities_total": 73,
        "opportunities_automatic": 70,
        "opportunities_manual": 3,
        "checks": 4,
    }


def test_database_schema_version_is_current(tmp_path):
    database = tmp_path / "demo.db"
    _build(database)

    with connect(database) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION


def test_every_firm_name_is_synthetic(tmp_path):
    database = tmp_path / "demo.db"
    _build(database)

    with connect(database) as conn:
        firms = conn.execute("SELECT name, employer_key FROM firms").fetchall()
    names = [row["name"] for row in firms]
    assert len(names) == 14
    assert all(name.startswith("Example") for name in names)
    offices = [row["employer_key"] for row in firms if row["name"] == "Example Firm 01"]
    assert len(offices) == 2
    assert offices[0] == offices[1]


def test_every_stored_url_uses_example_test(tmp_path):
    database = tmp_path / "demo.db"
    _build(database)

    with connect(database) as conn:
        urls = [
            row["careers_url"]
            for row in conn.execute(
                "SELECT careers_url FROM firms WHERE careers_url IS NOT NULL"
            )
        ]
        urls.extend(
            row["url"]
            for row in conn.execute(
                "SELECT url FROM opportunities WHERE url IS NOT NULL"
            )
        )
        for row in conn.execute(
            "SELECT source_config FROM firms WHERE source_config IS NOT NULL"
        ):
            config = json.loads(row["source_config"])
            urls.extend(
                (
                    config["list_url"],
                    config["api_url_template"],
                    config["terms"]["url"],
                )
            )
    assert urls
    assert all(urlsplit(url).hostname == "example.test" for url in urls)


def test_automatic_opportunities_are_needs_review(tmp_path):
    database = tmp_path / "demo.db"
    _build(database)

    with connect(database) as conn:
        rows = conn.execute(
            """
            SELECT title, state FROM opportunities
            WHERE fingerprint NOT LIKE 'manual:%'
            """
        ).fetchall()
    assert len(rows) == 70
    assert all(row["state"] == "Needs review" for row in rows)


def test_manual_opportunities_have_future_and_past_open_deadlines(tmp_path):
    database = tmp_path / "demo.db"
    _build(database)

    with connect(database) as conn:
        rows = conn.execute(
            """
            SELECT deadline, state FROM opportunities
            WHERE fingerprint LIKE 'manual:%'
            """
        ).fetchall()
    assert len(rows) == 3
    deadlines = [row["deadline"] for row in rows]
    assert any(date.fromisoformat(value) > TODAY for value in deadlines if value)
    assert any(
        date.fromisoformat(row["deadline"]) < TODAY and row["state"] == "Open"
        for row in rows
        if row["deadline"]
    )
    assert any(row["deadline"] is None for row in rows)


def test_applications_cover_at_least_four_stages(tmp_path):
    database = tmp_path / "demo.db"
    _build(database)

    with connect(database) as conn:
        stages = {
            row["stage"]
            for row in conn.execute("SELECT DISTINCT stage FROM applications")
        }
    assert len(stages) >= 4
    assert "To research" in stages


def test_next_action_query_returns_all_required_date_groups(tmp_path):
    database = tmp_path / "demo.db"
    _build(database)

    with connect(database) as conn:
        actions = list_next_actions(conn, TODAY.isoformat())
    assert len(actions["overdue"]) >= 2
    assert len(actions["today"]) >= 1
    assert len(actions["upcoming"]) >= 2
    assert len(actions["no_date"]) >= 1


def test_automated_firm_has_a_terms_record(tmp_path):
    database = tmp_path / "demo.db"
    _build(database)

    with connect(database) as conn:
        row = conn.execute(
            "SELECT monitoring, source_config FROM firms "
            "WHERE monitoring = 'automated'"
        ).fetchone()
    assert row is not None
    assert row["monitoring"] == "automated"
    terms = json.loads(row["source_config"])["terms"]
    assert terms["url"] == "https://example.test/legal"
    assert terms["reviewed_on"] == TODAY.isoformat()
    assert terms["reading"] == "silent"


def test_failed_and_manual_checks_are_recorded(tmp_path):
    database = tmp_path / "demo.db"
    _build(database)

    with connect(database) as conn:
        checks = conn.execute(
            "SELECT firm_id, result, evidence_snippet FROM checks"
        ).fetchall()
        firms = conn.execute(
            "SELECT id, monitoring, careers_url, source_type FROM firms"
        ).fetchall()
    failed_check = next(row for row in checks if row["result"] == "failed")
    manual_check = next(
        row for row in checks
        if row["evidence_snippet"] == "manual: checked by user"
    )
    automated_firm_id = next(
        row["id"] for row in firms if row["monitoring"] == "automated"
    )
    manual_link_firm = next(
        row
        for row in firms
        if row["careers_url"] == "https://example.test/careers/14"
    )
    assert failed_check["firm_id"] != manual_check["firm_id"]
    assert failed_check["firm_id"] != automated_firm_id
    assert manual_link_firm["id"] == manual_check["firm_id"]
    assert manual_link_firm["careers_url"] == "https://example.test/careers/14"


def test_same_today_produces_identical_database_content(tmp_path):
    first = tmp_path / "first.db"
    second = tmp_path / "second.db"

    first_summary = _build(first)
    second_summary = _build(second)

    assert first_summary == second_summary
    assert _database_snapshot(first) == _database_snapshot(second)


def test_existing_database_requires_force_and_force_rebuilds(tmp_path, capsys):
    database = tmp_path / "demo.db"
    _build(database)

    assert DEMO_SCRIPT.main(["--db", str(database), "--today", TODAY.isoformat()]) == 2
    assert "pass --force" in capsys.readouterr().err
    assert (
        DEMO_SCRIPT.main(
            ["--db", str(database), "--force", "--today", TODAY.isoformat()]
        )
        == 0
    )
    with connect(database) as conn:
        assert conn.execute("SELECT COUNT(*) FROM firms").fetchone()[0] == 14


def test_refuses_protected_database_paths(tmp_path, monkeypatch, capsys):
    protected_database = ROOT / "data" / "tracker.db"
    assert (
        DEMO_SCRIPT.main(
            ["--db", str(protected_database), "--today", TODAY.isoformat()]
        )
        == 2
    )
    assert "protected database path" in capsys.readouterr().err

    configured_database = tmp_path / "configured.sqlite"
    monkeypatch.setenv("TRACKER_DB", str(configured_database))
    assert (
        DEMO_SCRIPT.main(
            ["--db", str(configured_database), "--today", TODAY.isoformat()]
        )
        == 2
    )
    assert "protected database path" in capsys.readouterr().err

    arbitrary_tracker_file = tmp_path / "another" / "tracker.db"
    assert (
        DEMO_SCRIPT.main(
            ["--db", str(arbitrary_tracker_file), "--today", TODAY.isoformat()]
        )
        == 2
    )
    assert "protected database path" in capsys.readouterr().err


def test_build_makes_no_network_connection(tmp_path, monkeypatch):
    def deny_connection(*args, **kwargs):
        raise AssertionError("demo database build attempted a network connection")

    monkeypatch.setattr(socket.socket, "connect", deny_connection)

    _build(tmp_path / "demo.db")


def test_script_contains_no_non_example_http_addresses():
    source = SCRIPT_PATH.read_text(encoding="utf-8")
    addresses = re.findall(r"https?://[^\s\"'<>)}]+", source, flags=re.IGNORECASE)

    assert addresses
    assert all(urlsplit(address).hostname == "example.test" for address in addresses)


def test_build_never_creates_a_fetcher_or_transport(tmp_path, monkeypatch):
    from tracker.triage.cache import RecordingTransport, ReplayTransport
    from tracker.triage.fetcher import Fetcher
    from tracker.triage.transport import _NoRedirect

    def deny_instantiation(self, *args, **kwargs):
        raise AssertionError(f"{type(self).__name__} must not be instantiated")

    for transport_class in (
        Fetcher,
        RecordingTransport,
        ReplayTransport,
        _NoRedirect,
    ):
        monkeypatch.setattr(transport_class, "__init__", deny_instantiation)

    _build(tmp_path / "demo.db")


def test_build_works_without_tracker_contact(tmp_path, monkeypatch):
    monkeypatch.delenv("TRACKER_CONTACT", raising=False)

    _build(tmp_path / "demo.db")


def test_importing_the_script_opens_no_socket():
    program = """
import importlib.util
import socket
import sys

def deny_socket(*args, **kwargs):
    raise AssertionError("socket operation during script import")

socket.socket.connect = deny_socket
socket.create_connection = deny_socket
socket.getaddrinfo = deny_socket
spec = importlib.util.spec_from_file_location("make_demo_db", sys.argv[1])
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
"""
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(ROOT / "src")
    completed = subprocess.run(
        [sys.executable, "-c", program, str(SCRIPT_PATH)],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
