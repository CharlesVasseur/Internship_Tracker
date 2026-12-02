"""The data and page helpers remain importable without optional Streamlit."""

import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent.parent
SOURCE_ROOT = ROOT / "src"


def test_non_streamlit_modules_import_when_streamlit_is_unavailable():
    program = """
import sys
sys.modules["streamlit"] = None
import tracker.check_all
import tracker.monitor
import tracker.queries
import tracker.service
import tracker.checks
import tracker.importer
import tracker.opportunity_filter
import tracker.ui.firms_list
import tracker.ui.table_edits
import tracker.ui.todo_page
import tracker.ui.monitoring_page
import tracker.ui.page_origins
import tracker.ui.stage_markers
"""
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(SOURCE_ROOT)
    result = subprocess.run(
        [sys.executable, "-c", program],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
