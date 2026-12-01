"""Offline AppTest coverage for the four-tab firm detail view."""

from datetime import date
import importlib.util
import os
from pathlib import Path
import socket
import sqlite3

import pytest

pytest.importorskip("streamlit")

from ui_helpers import _streamlit_socketpair
import tracker.ui.firm_view as firm_view_module


ROOT = Path(__file__).resolve().parent.parent
REMOVED_LABELS = (
    "Actuarial depth",
    "Language fit",
    "Work authorisation",
    "Last verified",
    "Linked opportunity",
    "Add another application for this firm",
    "Stage of the new application",
    "Add application",
)


@pytest.fixture
def demo_database(tmp_path, monkeypatch):
    """Build the standard synthetic database without network access."""
    script_path = ROOT / "scripts" / "make_demo_db.py"
    spec = importlib.util.spec_from_file_location(
        "make_demo_db_firm_view_test",
        script_path,
    )
    assert spec is not None and spec.loader is not None
    demo_script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo_script)

    database_path = tmp_path / "demo.sqlite"
    demo_script.build_demo_db(database_path, date(2026, 11, 29))
    monkeypatch.setenv("TRACKER_DB", str(database_path))
    return database_path


def _firm_id_for_kind(database_path: Path, kind: str) -> int:
    """Find one demo firm matching the requested data shape."""
    if kind == "manual":
        query = """
            SELECT f.id
            FROM firms AS f
            WHERE f.monitoring = 'manual'
              AND NOT EXISTS (
                  SELECT 1 FROM opportunities AS o WHERE o.firm_id = f.id
              )
            ORDER BY f.id
            LIMIT 1
        """
        parameters = ()
    elif kind == "automated_70":
        query = """
            SELECT f.id
            FROM firms AS f
            JOIN opportunities AS o ON o.firm_id = f.id
            WHERE f.monitoring = 'automated'
            GROUP BY f.id
            HAVING COUNT(*) = 70
            ORDER BY f.id
            LIMIT 1
        """
        parameters = ()
    elif kind == "two_applications":
        query = """
            SELECT firm_id
            FROM applications
            GROUP BY firm_id
            HAVING COUNT(*) = 2
            ORDER BY firm_id
            LIMIT 1
        """
        parameters = ()
    elif kind == "manual_opportunity":
        query = """
            SELECT DISTINCT f.id
            FROM firms AS f
            JOIN opportunities AS o ON o.firm_id = f.id
            WHERE o.fingerprint LIKE 'manual:%'
            ORDER BY f.id
            LIMIT 1
        """
        parameters = ()
    else:
        raise ValueError(f"unknown demo firm kind: {kind}")

    with sqlite3.connect(database_path) as connection:
        row = connection.execute(query, parameters).fetchone()
    assert row is not None, f"demo database has no {kind} firm"
    return row[0]


def _app_for_firm(database_path: Path, firm_id: int, monkeypatch):
    """Open the Firms detail page in an offline Streamlit AppTest."""
    streamlit_testing = pytest.importorskip("streamlit.testing.v1")
    if os.name == "nt":
        monkeypatch.setattr(socket, "socketpair", _streamlit_socketpair)
    monkeypatch.setenv("TRACKER_DB", str(database_path))
    app = streamlit_testing.AppTest.from_file(
        str(ROOT / "src" / "tracker" / "ui" / "app.py")
    )
    app.run(timeout=15)
    app.session_state["firms_view"] = "detail"
    app.session_state["selected_firm_id"] = firm_id
    app.run(timeout=15)
    return app


@pytest.mark.parametrize(
    "kind",
    ("manual", "automated_70", "two_applications", "manual_opportunity"),
)
def test_firm_view_smoke_for_demo_firm_types(
    kind,
    demo_database,
    monkeypatch,
):
    """Each demo firm type renders the header and four tabs without errors."""
    firm_id = _firm_id_for_kind(demo_database, kind)
    app = _app_for_firm(demo_database, firm_id, monkeypatch)

    assert not app.exception
    with sqlite3.connect(demo_database) as connection:
        firm_name = connection.execute(
            "SELECT name FROM firms WHERE id = ?",
            (firm_id,),
        ).fetchone()[0]
    assert any(firm_name in element.value for element in app.header)
    assert [element.label for element in app.tabs] == [
        "Overview",
        "Application",
        "Opportunities",
        "Monitoring",
    ]
    if kind == "manual":
        assert any(
            "Monitoring status: Manual" in element.value
            for element in app.markdown
        )


def test_firm_view_does_not_render_removed_content_or_link_selectbox(
    demo_database,
    monkeypatch,
):
    """Cut fields and application controls no longer appear in the detail UI."""
    firm_id = _firm_id_for_kind(demo_database, "two_applications")
    app = _app_for_firm(demo_database, firm_id, monkeypatch)

    widget_labels = [
        element.label
        for collection in (
            app.button,
            app.checkbox,
            app.date_input,
            app.multiselect,
            app.radio,
            app.selectbox,
            app.text_area,
            app.text_input,
        )
        for element in collection
    ]
    assert not any(
        removed_label in label
        for removed_label in REMOVED_LABELS
        for label in widget_labels
    )
    assert not any(
        element.label == "Linked opportunity"
        for element in app.selectbox
    )


def test_saving_application_keeps_application_tab_selected(
    demo_database,
    monkeypatch,
):
    """Saving an application reruns into the same selected tab."""
    firm_id = _firm_id_for_kind(demo_database, "two_applications")
    app = _app_for_firm(demo_database, firm_id, monkeypatch)
    tab_key = f"firm_tabs_{firm_id}"
    app.session_state[tab_key] = "Application"
    app.run(timeout=15)

    assert not app.exception
    assert app.session_state[tab_key] == "Application"
    save_button = next(
        button
        for button in app.button
        if button.label == "Save application"
    )
    save_button.click().run(timeout=15)

    assert not app.exception
    assert app.session_state[tab_key] == "Application"


def test_check_now_calls_shared_live_check(
    demo_database,
    monkeypatch,
):
    """The Monitoring tab routes Check now through the shared live function."""
    firm_id = _firm_id_for_kind(demo_database, "automated_70")
    calls = []

    def fake_live_check(connection, called_firm_id):
        calls.append((connection, called_firm_id))
        return {"kind": "ok", "message": "Synthetic check message"}

    monkeypatch.setattr(firm_view_module, "run_live_check", fake_live_check)
    app = _app_for_firm(demo_database, firm_id, monkeypatch)
    tab_key = f"firm_tabs_{firm_id}"
    app.session_state[tab_key] = "Monitoring"
    app.run(timeout=15)

    check_button = next(
        button
        for button in app.button
        if button.label == "Check now (automatic)"
    )
    check_button.click().run(timeout=15)

    assert not app.exception
    assert len(calls) == 1
    assert calls[0][1] == firm_id
    assert any(
        "Synthetic check message" in element.value
        for element in app.success
    )
