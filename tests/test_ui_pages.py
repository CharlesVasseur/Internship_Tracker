"""Offline AppTest coverage for the registered UI pages."""

import pytest

pytest.importorskip("streamlit")
streamlit_testing = pytest.importorskip("streamlit.testing.v1")

from datetime import date
import importlib.util
import json
import os
from pathlib import Path
import socket

import tracker.queries as queries_module
from tracker.models import APPLICATION_STAGES
from tracker.ui.monitoring_page import (
    MONITORING_OPEN_KEY,
    MONITORING_ROWS_KEY,
)
from tracker.ui.page_origins import FIRMS_ORIGIN_PAGE_KEY
from tracker.ui.stage_markers import STAGE_MARKERS
from tracker.ui.todo_page import (
    TODO_OPEN_KEY,
    TODO_ROWS_KEY,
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
    if os.name == "nt":
        monkeypatch.setattr(socket, "socketpair", _streamlit_socketpair)
    monkeypatch.setenv("TRACKER_DB", str(database_path))
    return streamlit_testing.AppTest.from_file(str(APP_PATH)).run(timeout=15)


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
    ("page_path", "open_key", "rows_key", "expected_origin"),
    [
        ("todo_page.py", TODO_OPEN_KEY, TODO_ROWS_KEY, "todo"),
        (
            "monitoring_page.py",
            MONITORING_OPEN_KEY,
            MONITORING_ROWS_KEY,
            "monitoring",
        ),
    ],
)
def test_open_button_switches_to_firm_detail(
    demo_database,
    monkeypatch,
    page_path,
    open_key,
    rows_key,
    expected_origin,
):
    app = _app_test(demo_database, monkeypatch)
    app.switch_page(page_path).run(timeout=15)
    firm_id = app.session_state[rows_key][0]["_firm_id"]
    app.session_state[FIRMS_ORIGIN_PAGE_KEY] = "stale"
    app.session_state[open_key] = {"row": 0, "label": "Open"}
    app.run(timeout=15)

    assert not app.exception
    assert app.session_state["selected_firm_id"] == firm_id
    assert app.session_state["firms_view"] == "detail"
    assert app.session_state[FIRMS_ORIGIN_PAGE_KEY] == expected_origin


@pytest.mark.parametrize(
    ("page_path", "expected_origin"),
    [
        ("todo_page.py", "todo"),
        ("monitoring_page.py", "monitoring"),
    ],
)
def test_back_returns_to_the_origin_page_and_clears_origin(
    demo_database,
    monkeypatch,
    page_path,
    expected_origin,
):
    app = _app_test(demo_database, monkeypatch)
    app.session_state[FIRMS_ORIGIN_PAGE_KEY] = expected_origin
    app.session_state["firms_view"] = "detail"
    app.session_state["selected_firm_id"] = 1
    app.run(timeout=15)

    app.button(key="back_to_firms_list").click().run(timeout=15)

    assert not app.exception
    assert FIRMS_ORIGIN_PAGE_KEY not in app.session_state
    assert app.session_state["firms_view"] == "list"
    columns = list(app.dataframe[0].value.columns)
    if page_path == "todo_page.py":
        assert "When" in columns
    else:
        assert "Terms reading" in columns


def test_back_without_origin_returns_to_the_firms_list(
    demo_database,
    monkeypatch,
):
    app = _app_test(demo_database, monkeypatch)
    app.session_state["firms_view"] = "detail"
    app.session_state["selected_firm_id"] = 1
    app.run(timeout=15)

    app.button(key="back_to_firms_list").click().run(timeout=15)

    assert not app.exception
    assert app.session_state["firms_view"] == "list"
    assert "selected_firm_id" not in app.session_state
    assert app.data_editor


def test_firms_editor_hides_last_check_and_formats_stage_options(
    demo_database,
    monkeypatch,
):
    app = _app_test(demo_database, monkeypatch)
    editor = app.data_editor[0]
    columns = json.loads(editor.proto.columns)

    assert "Last check" not in editor.proto.column_order
    assert "Last check" not in columns
    stage_options = columns["Stage"]["type_config"]["options"]
    assert [option["value"] for option in stage_options] == list(
        APPLICATION_STAGES
    )
    assert {
        option["value"]: option["label"] for option in stage_options
    } == {
        stage: (
            f"{marker} {stage}" if marker else stage
        )
        for stage, marker in STAGE_MARKERS.items()
    }
