"""Build a fully synthetic tracker database for screenshots and demonstrations."""

from __future__ import annotations

from contextlib import closing
from datetime import date, datetime, time, timedelta
from pathlib import Path
import argparse
import os
import sqlite3
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from openpyxl import Workbook

from tracker.adapters.base import AdapterResult, Listing
from tracker.checks import apply_check_result
from tracker.db import connect
from tracker.importer import ImportValidationError, REQUIRED_HEADERS, import_excel
from tracker.service import (
    add_application,
    add_manual_opportunity,
    add_note,
    record_manual_check,
    save_application,
    set_firm_monitoring,
    update_firm_link,
)


COUNTRIES = ("France", "Luxembourg", "Switzerland", "Spain", "Portugal")
OPPORTUNITY_COUNT = 70


class DemoDatabaseError(ValueError):
    """A demo database path is unsafe or cannot be rebuilt safely."""


def _today_value(value: str | date) -> date:
    """Parse the supplied date so every generated date shares one reference day."""
    if isinstance(value, datetime):
        raise ValueError("today must be a date, not a datetime")
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError("today must be YYYY-MM-DD") from error


def _check_database_path(db_path: str | Path) -> Path:
    """Refuse the live tracker database and any file named tracker.db."""
    resolved = Path(db_path).expanduser().resolve()
    protected_paths = {(ROOT / "data" / "tracker.db").resolve()}
    configured_path = os.environ.get("TRACKER_DB")
    if configured_path:
        protected_paths.add(Path(configured_path).expanduser().resolve())

    if resolved in protected_paths or resolved.name.casefold() == "tracker.db":
        raise DemoDatabaseError(f"refusing to use protected database path: {resolved}")
    return resolved


def _firm_rows(today: date) -> list[dict[str, object]]:
    """Return synthetic importer rows, including two offices for one employer."""
    rows: list[dict[str, object]] = []
    offices = [("Example Firm 01", "France"), ("Example Firm 01", "Luxembourg")]
    offices.extend(
        (f"Example Firm {number:02d}", COUNTRIES[(number - 2) % len(COUNTRIES)])
        for number in range(2, 14)
    )

    for index, (name, country) in enumerate(offices, start=1):
        rows.append(
            {
                "Company": name,
                "Country": country,
                "City": "Example City",
                "Category": "Example category",
                "Actuarial depth": "Core",
                "Role types": "Internship",
                "Internship type": "Summer",
                "Eligibility": "Student",
                "Priority": f"P{((index - 1) % 4) + 1}",
                "Language fit": "English",
                "Opening window": "Example season",
                "Application link / contact": "Careers search",
                "Work authorisation (CH only)": "",
                "Notes": "Synthetic demo firm record.",
                "Last verified": today,
                "Status": "To research",
                "Next action date": None,
            }
        )
    return rows


def _write_demo_workbook(path: Path, today: date) -> None:
    """Write the temporary workbook in the importer's verified layout."""
    workbook = Workbook()
    try:
        sheet = workbook.active
        sheet.title = "Tracker"
        headers = list(REQUIRED_HEADERS)
        sheet.append(headers)
        link_column = headers.index("Application link / contact") + 1

        for index, row in enumerate(_firm_rows(today), start=1):
            sheet.append([row[header] for header in headers])
            sheet.cell(index + 1, link_column).hyperlink = (
                f"https://example.test/firms/{index:02d}"
            )
        workbook.save(path)
    finally:
        workbook.close()


def _timestamp(day: date, hour: int, minute: int = 0) -> str:
    """Return a stable ISO timestamp on the demo date."""
    return datetime.combine(day, time(hour, minute)).isoformat()


def _automatic_listings(today: date) -> tuple[Listing, ...]:
    """Create the same 70 synthetic listings for each automated check."""
    listings = []
    for number in range(1, OPPORTUNITY_COUNT + 1):
        if number <= 6:
            title = f"Example Actuarial Intern {number:02d}"
            description = "Synthetic actuarial internship opportunity."
        elif number <= 12:
            title = f"Example Pricing Analyst Intern {number:02d}"
            description = "Synthetic pricing internship opportunity."
        else:
            title = f"Example Sales Manager {number:02d}"
            description = "Synthetic internship opportunity in a general business team."
        listings.append(
            Listing(
                source_job_id=f"demo-job-{number:02d}",
                title=title,
                location_raw="Example City",
                url=f"https://example.test/jobs/{number:02d}",
                posted_date=today.isoformat(),
                description=description,
                language="en",
            )
        )
    return tuple(listings)


def _add_applications(conn: sqlite3.Connection, firm_ids: list[int], today: date) -> None:
    """Advance six imported applications through dated stages and add notes."""
    applications = conn.execute(
        "SELECT id, firm_id FROM applications ORDER BY id"
    ).fetchall()
    application_by_firm = {row["firm_id"]: row["id"] for row in applications}
    stage_names = (
        "Contacted",
        "Applied",
        "Online assessment",
        "Online interview",
        "In-person interview",
        "Offer",
    )
    action_dates = (
        today - timedelta(days=3),
        today - timedelta(days=1),
        today,
        today + timedelta(days=2),
        today + timedelta(days=7),
        None,
    )

    for index, (stage, action_date) in enumerate(
        zip(stage_names, action_dates, strict=True)
    ):
        firm_id = firm_ids[index]
        activity_date = today - timedelta(days=(20, 16, 12, 8, 4, 1)[index])
        save_application(
            conn,
            application_by_firm[firm_id],
            stage=stage,
            on_date=activity_date,
            next_action="Prepare a synthetic application update",
            next_action_date=action_date,
            notes="Synthetic application progress.",
        )
        add_note(
            conn,
            application_by_firm[firm_id],
            "Synthetic progress note.",
            on_date=activity_date,
        )

    second_application_date = today - timedelta(days=2)
    second_application_id = add_application(
        conn,
        firm_ids[0],
        on_date=second_application_date,
    )
    save_application(
        conn,
        second_application_id,
        stage="To research",
        on_date=second_application_date,
        next_action="Prepare synthetic materials",
        next_action_date=None,
        notes="Synthetic second application.",
    )
    add_note(
        conn,
        second_application_id,
        "Synthetic second-application note.",
        on_date=second_application_date,
    )


def _add_manual_opportunities(
    conn: sqlite3.Connection,
    firm_ids: list[int],
    today: date,
) -> None:
    """Create manual opportunities and replace generated IDs with stable fingerprints."""
    specifications = (
        (firm_ids[8], "Example Internship Opportunity 01", today + timedelta(days=5)),
        (firm_ids[9], "Example Internship Opportunity 02", today - timedelta(days=2)),
        (firm_ids[10], "Example Internship Opportunity 03", None),
    )
    with conn:
        for index, (firm_id, title, deadline) in enumerate(specifications, start=1):
            opportunity_id = add_manual_opportunity(
                conn,
                firm_id,
                title,
                url=f"https://example.test/manual/{index:02d}",
                location="Example City",
                deadline=deadline,
                notes="Synthetic manual opportunity.",
                state="Open",
                on_date=today,
            )
            # The service creates random fingerprints and has no deterministic-ID option.
            conn.execute(
                "UPDATE opportunities SET fingerprint = ? WHERE id = ?",
                (f"manual:demo-{index:02d}", opportunity_id),
            )


def _add_monitoring_and_checks(
    conn: sqlite3.Connection,
    firm_ids: list[int],
    today: date,
) -> None:
    """Save synthetic monitoring settings, successful results, and two other checks."""
    automated_firm_id = firm_ids[6]
    set_firm_monitoring(
        conn,
        automated_firm_id,
        adapter="paged_cards",
        list_url="https://example.test/careers",
        api_url_template="https://example.test/api/jobs?page={page}",
        terms_url="https://example.test/legal",
        terms_reading="silent",
        terms_reviewed_on=today,
        terms_note="Synthetic demo terms record.",
        on_date=today,
    )

    listings = _automatic_listings(today)
    for start_hour in (9, 10):
        apply_check_result(
            conn,
            automated_firm_id,
            AdapterResult(
                "ok",
                listings=listings,
                evidence=("Synthetic offline demo check.",),
            ),
            started_at=_timestamp(today, start_hour),
            finished_at=_timestamp(today, start_hour, 1),
        )

    apply_check_result(
        conn,
        firm_ids[12],
        AdapterResult("failed", error="Synthetic offline check failure."),
        started_at=_timestamp(today, 11),
        finished_at=_timestamp(today, 11, 1),
    )
    record_manual_check(conn, firm_ids[13], _timestamp(today, 12))
    update_firm_link(
        conn,
        firm_ids[13],
        "https://example.test/careers/14",
        "careers_page",
    )


def build_demo_db(
    db_path: str | Path,
    today: str | date,
    *,
    force: bool = False,
) -> dict[str, int]:
    """Build a database containing only deterministic synthetic demo records."""
    demo_day = _today_value(today)
    resolved_path = _check_database_path(db_path)
    if resolved_path.exists():
        if not force:
            raise DemoDatabaseError(
                f"database already exists: {resolved_path}; pass --force to rebuild"
            )
        if not resolved_path.is_file():
            raise DemoDatabaseError(
                f"refusing to remove a non-file database path: {resolved_path}"
            )
        resolved_path.unlink()
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="tracker-demo-") as temporary_directory:
        workbook_path = Path(temporary_directory) / "demo.xlsx"
        _write_demo_workbook(workbook_path, demo_day)
        import_excel(workbook_path, resolved_path, "default")

    with closing(connect(resolved_path)) as conn:
        firm_ids = [
            row["id"]
            for row in conn.execute("SELECT id FROM firms ORDER BY id")
        ]
        if len(firm_ids) != 14:
            raise RuntimeError(f"expected 14 imported firms, got {len(firm_ids)}")

        _add_applications(conn, firm_ids, demo_day)
        _add_manual_opportunities(conn, firm_ids, demo_day)
        _add_monitoring_and_checks(conn, firm_ids, demo_day)

        summary = {
            "firms": conn.execute("SELECT COUNT(*) FROM firms").fetchone()[0],
            "applications": conn.execute(
                "SELECT COUNT(*) FROM applications"
            ).fetchone()[0],
            "activities": conn.execute(
                "SELECT COUNT(*) FROM activities"
            ).fetchone()[0],
            "opportunities_total": conn.execute(
                "SELECT COUNT(*) FROM opportunities"
            ).fetchone()[0],
            "opportunities_automatic": conn.execute(
                "SELECT COUNT(*) FROM opportunities "
                "WHERE fingerprint NOT LIKE 'manual:%'"
            ).fetchone()[0],
            "opportunities_manual": conn.execute(
                "SELECT COUNT(*) FROM opportunities "
                "WHERE fingerprint LIKE 'manual:%'"
            ).fetchone()[0],
            "checks": conn.execute("SELECT COUNT(*) FROM checks").fetchone()[0],
        }
    return summary


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments, build the database, and print stable summary counts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="data/demo.db")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    args = parser.parse_args(argv)

    try:
        summary = build_demo_db(args.db, args.today, force=args.force)
    except (DemoDatabaseError, OSError, sqlite3.Error, ImportValidationError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    print("Demo database summary:")
    for key, value in summary.items():
        print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
