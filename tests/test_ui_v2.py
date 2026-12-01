"""Offline tests for the UI v2 page helpers."""

import ast
from pathlib import Path

from tracker.ui.firms_list import firm_id_for_row
from tracker.ui.monitoring_page import build_monitoring_rows
from tracker.ui.todo_page import build_todo_rows


ROOT = Path(__file__).resolve().parent.parent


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
