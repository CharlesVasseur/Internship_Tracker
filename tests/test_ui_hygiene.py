"""Offline UI configuration and hygiene checks."""

from datetime import date
import importlib.util
import os
from pathlib import Path
import re
import socket

import pytest

from tracker.db import connect

ROOT = Path(__file__).resolve().parent.parent
SOURCE_ROOT = ROOT / "src"
_ORIGINAL_SOCKETPAIR = socket.socketpair
_ORIGINAL_SOCKET_CONNECT = socket.socket.connect


def _source_files():
    return [path for path in SOURCE_ROOT.rglob("*") if path.is_file()]


def test_source_has_no_spike_captions_or_headings():
    heading_pattern = re.compile(r"\bS\d+[a-z]? —")
    violations = []
    for path in _source_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        if "What to check" in text or heading_pattern.search(text):
            violations.append(str(path.relative_to(ROOT)))

    assert violations == []


def test_source_has_no_pandas_imports():
    violations = []
    for path in _source_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        if "import pandas" in text or "from pandas" in text:
            violations.append(str(path.relative_to(ROOT)))

    assert violations == []


def test_streamlit_config_uses_theme_v1_and_preserves_local_server_settings():
    import tomllib

    config = tomllib.loads(
        (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    )

    assert config == {
        "browser": {"gatherUsageStats": False},
        "server": {"address": "127.0.0.1"},
        "theme": {
            "base": "dark",
            "primaryColor": "#6B9AC4",
            "backgroundColor": "#080F23",
            "secondaryBackgroundColor": "#0E183D",
            "textColor": "#FAF3DD",
        },
        "client": {"toolbarMode": "minimal"},
    }


def _streamlit_socketpair(*args, **kwargs):
    """Create Streamlit's Windows event-loop pipe while restoring the guard immediately."""
    guarded_connect = socket.socket.connect
    socket.socket.connect = _ORIGINAL_SOCKET_CONNECT
    try:
        return _ORIGINAL_SOCKETPAIR(*args, **kwargs)
    finally:
        socket.socket.connect = guarded_connect


def test_landing_page_renders_against_a_synthetic_demo_database(
    tmp_path,
    monkeypatch,
):
    streamlit_testing = pytest.importorskip("streamlit.testing.v1")
    if os.name == "nt":
        monkeypatch.setattr(socket, "socketpair", _streamlit_socketpair)

    script_path = ROOT / "scripts" / "make_demo_db.py"
    spec = importlib.util.spec_from_file_location("make_demo_db_ui_test", script_path)
    assert spec is not None and spec.loader is not None
    demo_script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo_script)

    monkeypatch.delenv("TRACKER_DB", raising=False)
    database_path = tmp_path / "demo.sqlite"
    demo_script.build_demo_db(database_path, date(2026, 11, 29))
    monkeypatch.setenv("TRACKER_DB", str(database_path))

    app = streamlit_testing.AppTest.from_file(
        str(ROOT / "src" / "tracker" / "ui" / "app.py")
    )
    app.run(timeout=15)

    assert not app.exception
    assert app.dataframe
    assert app.data_editor

    app.session_state["firms_country_filter"] = ["France"]
    app.run(timeout=15)
    app.session_state["firms_open_button"] = {"row": 0, "label": "Open"}
    app.run(timeout=15)

    assert not app.exception
    assert app.session_state["firms_view"] == "detail"
    assert app.session_state["selected_firm_id"] == 1
    app.button(key="back_to_firms_list").click().run(timeout=15)

    assert not app.exception
    assert app.session_state["firms_view"] == "list"
    assert app.session_state["firms_country_filter"] == ["France"]

    snapshot = app.session_state["firms_editor_snapshot"]
    position = next(
        index
        for index, row in enumerate(snapshot)
        if row["n_applications"] == 1
    )
    application_id = snapshot[position]["application_id"]
    app.session_state["firms_editor_0"] = {
        "edited_rows": {position: {"Next action": "Synthetic AppTest edit"}},
        "added_rows": [],
        "deleted_rows": [],
    }
    app.run(timeout=15)

    with connect(database_path) as connection:
        application = connection.execute(
            "SELECT next_action FROM applications WHERE id = ?",
            (application_id,),
        ).fetchone()
    assert (
        not app.exception
        and app.session_state["firms_editor_version"] == 1
        and application["next_action"] == "Synthetic AppTest edit"
    )
