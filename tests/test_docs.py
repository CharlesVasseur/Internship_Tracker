from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from tracker import db
from tracker.monitor import MIN_MINUTES_BETWEEN_CHECKS


ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS = (
    ROOT / "README.md",
    ROOT / "docs" / "usage.md",
    ROOT / "docs" / "monitoring.md",
    ROOT / "docs" / "development.md",
    ROOT / "docs" / "data_model.md",
)


def test_readme_has_between_80_and_120_lines():
    lines = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    assert 80 <= len(lines) <= 120


def test_relative_markdown_links_point_to_existing_files():
    missing = []
    link_pattern = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    for document in DOCUMENTS:
        text = document.read_text(encoding="utf-8")
        for target in link_pattern.findall(text):
            parsed = urlsplit(target)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            linked_file = document.parent / unquote(parsed.path)
            if not linked_file.exists():
                missing.append(f"{document.relative_to(ROOT)}: {target}")
    assert missing == []


def test_readme_reports_the_automatic_check_cooldown():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"{MIN_MINUTES_BETWEEN_CHECKS} minutes" in text


def test_usage_defines_contacted_and_applied_and_submitted_date():
    text = (ROOT / "docs" / "usage.md").read_text(encoding="utf-8")
    folded_text = text.casefold()
    stages = (
        "To research",
        "Contacted",
        "Applied",
        "Online assessment",
        "Online interview",
        "In-person interview",
        "Offer",
        "Rejected",
    )
    positions = [text.index(f"| {stage} |") for stage in stages]
    assert positions == sorted(positions)
    assert "informal outreach" in folded_text
    assert "formal application" in folded_text
    assert "submitted_date" in text


def test_data_model_documents_deadline_and_current_schema_version():
    text = (ROOT / "docs" / "data_model.md").read_text(encoding="utf-8")
    assert "deadline" in text
    assert f"version **{db.SCHEMA_VERSION}**" in text
