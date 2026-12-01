"""Offline tests for the UI v2 page helpers and app shell."""

from datetime import date
import ast
import importlib.util
import os
from pathlib import Path
import socket

import pytest

import tracker.queries as queries_module
from tracker.ui.firms_list import firm_id_for_row
from tracker.ui.monitoring_page import (
    MONITORING_OPEN_KEY,
    MONITORING_ROWS_KEY,
    build_monitoring_rows,
)
from tracker.ui.todo_page import (
    TODO_OPEN_KEY,
    TODO_ROWS_KEY,
    build_todo_rows,
)
from ui_helpers import _streamlit_socketpair


ROOT = Path(__file__).resolve().parent.parent
APP_PATH = ROOT / "src" / "tracker" / "ui" / "app.py"


@pytest.fixture
def demo_database(tmp_path, monkeypatch):
    """Build the standard synthetic database without network access."""
    script_path = ROOT / "scripts" / "make_demo_db.py"
    spec = importlib.util.spec_from_file_location(
        "make_demo_db_ui_v2_test",
        script_path,
    )
    assert spec is not None and spec.loader is not None
    demo_script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo_script)

    database_path = tmp_path / "demo.db"
    demo_script.build_demo_db(database_path, date.today())
    monkeypatch.setenv("TRACKER_DB", str(database_path))
    return database_path


def _app_test(database_path, monkeypatch):
    """Start an offline AppTest against a synthetic demo database."""
    streamlit_testing = pytest.importorskip("streamlit.testing.v1")
    if os.name == "nt":
        monkeypatch.setattr(socket, "socketpair", _streamlit_socketpair)
    monkeypatch.setenv("TRACKER_DB", str(database_path))
    return streamlit_testing.AppTest.from_file(str(APP_PATH)).run(timeout=15)


def _action(firm_id, action, action_date):
    """Build one synthetic next-action query record."""
    return {
        "firm_id": firm_id,
        "firm_name": f"Example Firm {firm_id}",
        "next_action": action,
        "next_action_date": action_date,
    }


def _opportunity(firm_id, title, deadline):
    """Build one synthetic opportunity-deadline query record."""
    return {
        "firm_id": firm_id,
        "firm_name": f"Example Firm {firm_id}",
        "title": title,
        "deadline": deadline,
    }


def test_build_todo_rows_uses_requested_order_and_formats_row_values():
    rows = build_todo_rows(
        {
            "overdue": [_action(1, "", "2026-11-28")],
            "today": [_action(2, "Call", "2026-11-29")],
            "upcoming": [_action(3, "Prepare", "2026-12-01")],
            "no_date": [_action(4, None, None)],
            "unreadable": [_action(5, "Review", "not-a-date")],
        },
        {
            "soon": [_opportunity(6, "Example Internship", "2026-12-02")],
            "passed": [_opportunity(7, "Past Internship", "2026-11-20")],
            "unreadable": [_opportunity(8, "Unclear Internship", "unknown")],
        },
    )

    assert [row["When"] for row in rows] == [
        "Overdue",
        "Today",
        "Next 7 days",
        "Deadlines (14 days)",
        "Deadline passed",
        "No date",
        "Unreadable date",
        "Unreadable date",
    ]
    assert rows[0]["What"] == "(no text)"
    assert tuple(rows[0]) == (
        "When",
        "Firm",
        "What",
        "Date",
        "Open",
        "_firm_id",
    )
    assert rows[0]["Date"] == "2026-11-28"
    assert rows[3]["What"] == "Deadline: Example Internship"
    assert rows[5]["Date"] == ""
    assert rows[6]["Date"] == "not-a-date"
    assert rows[7]["What"] == "Deadline: Unclear Internship"
    assert [row["_firm_id"] for row in rows] == [1, 2, 3, 6, 7, 4, 5, 8]


def test_build_todo_rows_returns_empty_for_empty_query_groups():
    assert build_todo_rows({}, {}) == []


def test_firm_id_for_todo_rows_maps_valid_positions_and_rejects_invalid_ones():
    rows = [{"_firm_id": 41}]

    assert firm_id_for_row(rows, 0) == 41
    assert firm_id_for_row(rows, 1) is None
    assert firm_id_for_row(rows, -1) is None
    assert firm_id_for_row([], 0) is None


def _automated_firm(firm_id, **values):
    """Build a synthetic firm with a validated automatic-check config."""
    return {
        "firm_id": firm_id,
        "name": f"Example Firm {firm_id}",
        "country": "France",
        "monitoring": "automated",
        "source_config": (
            '{"adapter":"paged_cards","list_url":"https://example.test/jobs",'
            '"api_url_template":"https://example.test/api?page={page}",'
            '"terms":{"url":"https://example.test/terms","reading":"silent",'
            '"reviewed_on":"2026-11-29"}}'
        ),
        **values,
    }


def test_build_monitoring_rows_only_includes_automated_firms_and_check_result():
    rows, manual_count = build_monitoring_rows(
        [
            _automated_firm(7),
            {
                "firm_id": 8,
                "name": "Example Manual Firm",
                "country": "Spain",
                "monitoring": "manual",
            },
        ],
        {
            7: {
                "checked_at": "2026-11-29T10:01:00",
                "result": "ok",
            }
        },
    )

    assert rows == [
        {
            "Firm": "Example Firm 7",
            "Country": "France",
            "Last check": "2026-11-29T10:01:00",
            "Result": "ok",
            "Terms reading": "silent",
            "Open": "Open",
            "_firm_id": 7,
        }
    ]
    assert manual_count == 1


def test_build_monitoring_rows_returns_empty_when_no_firms_are_automated():
    rows, manual_count = build_monitoring_rows(
        [{"firm_id": 8, "monitoring": "manual"}],
        {},
    )

    assert rows == []
    assert manual_count == 1


@pytest.mark.parametrize(
    ("page_path", "expected_element"),
    [
        (None, "firms"),
        ("todo_page.py", "todo"),
        ("monitoring_page.py", "monitoring"),
        ("about_page.py", "about"),
    ],
)
def test_registered_pages_render_without_exceptions(
    demo_database,
    monkeypatch,
    page_path,
    expected_element,
):
    app = _app_test(demo_database, monkeypatch)
    if page_path is not None:
        app.switch_page(page_path).run(timeout=15)

    assert not app.exception
    if expected_element == "firms":
        assert app.data_editor
    elif expected_element == "todo":
        assert app.dataframe
    elif expected_element == "monitoring":
        assert len(app.session_state[MONITORING_ROWS_KEY]) == 1
    else:
        assert app.title[0].value == "About this tool's requests"


def test_todo_page_shows_demo_action_and_deadline_groups(
    demo_database,
    monkeypatch,
):
    app = _app_test(demo_database, monkeypatch)
    app.switch_page("todo_page.py").run(timeout=15)
    rows = app.session_state[TODO_ROWS_KEY]

    assert not app.exception
    assert app.dataframe
    assert {
        "Overdue",
        "Today",
        "Next 7 days",
        "No date",
        "Deadlines (14 days)",
        "Deadline passed",
    }.issubset({row["When"] for row in rows})


def test_monitoring_page_shows_one_automated_firm_and_manual_count(
    demo_database,
    monkeypatch,
):
    app = _app_test(demo_database, monkeypatch)
    app.switch_page("monitoring_page.py").run(timeout=15)

    assert not app.exception
    assert len(app.session_state[MONITORING_ROWS_KEY]) == 1
    assert app.session_state[MONITORING_ROWS_KEY][0]["Result"] == "ok"
    assert any(element.value == "13 manual firms" for element in app.caption)


def test_monitoring_page_uses_automated_firms_query(
    demo_database,
    monkeypatch,
):
    original = queries_module.list_automated_firms
    calls = []

    def observe_query(connection):
        calls.append(True)
        return original(connection)

    monkeypatch.setattr(
        queries_module,
        "list_automated_firms",
        observe_query,
    )
    app = _app_test(demo_database, monkeypatch)
    app.switch_page("monitoring_page.py").run(timeout=15)

    assert not app.exception
    assert calls == [True]


def test_demo_header_disables_check_all_with_reason(
    demo_database,
    monkeypatch,
):
    app = _app_test(demo_database, monkeypatch)
    check_button = next(
        button
        for button in app.button
        if button.label == "⟳ Check automated firms"
    )

    assert not app.exception
    assert check_button.disabled
    assert any(
        "Demo database: checks are disabled" in element.value
        for element in app.caption
    )


def test_about_page_explains_request_limits_without_urls(
    demo_database,
    monkeypatch,
):
    app = _app_test(demo_database, monkeypatch)
    app.switch_page("about_page.py").run(timeout=15)
    page_text = " ".join(
        [app.title[0].value]
        + [element.value for element in app.markdown]
    )

    assert not app.exception
    assert "30" in page_text
    assert "8" in page_text
    assert "http" not in page_text.lower()


def test_database_header_uses_only_file_name_and_marks_demo(
    demo_database,
    monkeypatch,
):
    app = _app_test(demo_database, monkeypatch)
    database_caption = next(
        element.value
        for element in app.caption
        if element.value.startswith("Database:")
    )

    assert "Database: demo.db" in database_caption
    assert "DEMO" in database_caption
    assert str(demo_database) not in database_caption


@pytest.mark.parametrize(
    ("page_path", "open_key", "rows_key"),
    [
        ("todo_page.py", TODO_OPEN_KEY, TODO_ROWS_KEY),
        ("monitoring_page.py", MONITORING_OPEN_KEY, MONITORING_ROWS_KEY),
    ],
)
def test_open_button_switches_to_firm_detail(
    demo_database,
    monkeypatch,
    page_path,
    open_key,
    rows_key,
):
    app = _app_test(demo_database, monkeypatch)
    app.switch_page(page_path).run(timeout=15)
    firm_id = app.session_state[rows_key][0]["_firm_id"]
    app.session_state[open_key] = {"row": 0, "label": "Open"}
    app.run(timeout=15)

    assert not app.exception
    assert app.session_state["selected_firm_id"] == firm_id
    assert app.session_state["firms_view"] == "detail"


def test_ui_no_longer_imports_deleted_dashboard_pages():
    ui_root = ROOT / "src" / "tracker" / "ui"
    imported_modules = set()
    for path in ui_root.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module)
            elif isinstance(node, ast.Import):
                imported_modules.update(alias.name for alias in node.names)

    assert "tracker.ui.next_actions_page" not in imported_modules
    assert "tracker.ui.pipeline_page" not in imported_modules
