# Internship Tracker

[![tests](https://github.com/CharlesVasseur/Internship_Tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/CharlesVasseur/Internship_Tracker/actions/workflows/tests.yml)

A local Python dashboard for following internship opportunities at firms you choose. It runs on your
computer, stores records in SQLite, and makes no requests until you start a check.

**Status:** the *triage* module is complete and has run live. It decides, for each firm, how its careers page can be monitored (feed, structured data, recruiting system, plain HTML, JavaScript-only, or manual). The first live run (T6) on the 19 surveyed firms gave 1 automatic, 11 probable, 1 manual, 2 blocked and 4 unresolved, so the gate is UNDECIDED under the contract (see `docs/t6_handoff.md`). The module is also tested offline (synthetic scenarios, gap tests, random-input tests) on Windows, macOS and Linux through continuous integration. The local dashboard includes Next actions, Pipeline and Firms pages backed by SQLite.

## Quick start

Use Python 3.12. The UI dependency is the optional `ui` extra in `pyproject.toml`.
From the project folder in PowerShell, create a synthetic demo database if you do not already have one:

```powershell
$env:PYTHONPATH = "src"
if (-not (Test-Path "data/demo.db")) {
    python scripts/make_demo_db.py --db data/demo.db
}
$env:TRACKER_DB = "data/demo.db"
python -m streamlit run src/tracker/ui/app.py
```

The demo contains synthetic records, and automatic checks are disabled for `data/demo.db`.
Stop the local server with `Ctrl+C`. The app uses `data/tracker.db` when `TRACKER_DB` is unset.

## What it does

- **Firms:** browse and filter firms, then open a detail view for one firm.
- **Applications:** record a stage, next action, date, and activity history.
- **To do:** review next actions and opportunity deadlines.
- **Monitoring:** review automatic-check status and check history.
- **Opportunities:** review listings, deadlines, and manually recorded opportunities.

## Safety principles

- A person starts every app check; the triage tool runs only when a person invokes it.
- The polite Fetcher reads `robots.txt` first, sends GET requests, and verifies TLS.
- Requests are paced at no more than about 1 request per second per host; refusals stop the host.
- A failed or blocked check never means “no openings” and does not change opportunity state.
- Terms are read by a person; a flag is not permission or clearance.

## About this tool's requests

The app's Check now and Check automated firms actions, and the live triage command, are user-started.
Both app checks and triage use the same polite `Fetcher` implementation.

A check of the one supported site typically takes about 8 requests. The code allows at most 30 API
list pages by default, plus the listing request and `robots.txt` (32 request targets before retries or
redirects). A retryable failed request may be retried up to twice, and redirects can add requests, so
there is no fixed total-request cap. The page limit is stored in each source configuration.

At least 30 minutes separate automatic checks of the same firm. The cooldown compares naive local
times. Checks stop on 401, 403, or 429; TLS verification is never disabled. The User-Agent names the
project and includes a contact address. To request exclusion, contact the author through the
repository's issue tracker.

## Status and limits

The T1–T6 triage work is complete, and the local tracker supports one automated source adapter.
The tracker uses SQLite; its schema is version 2. The triage tool evaluates how a source could be
monitored; it is separate from extracting opportunities in the tracker.

- The 30-minute cooldown compares naive local times and applies to automatic checks.
- Only one automated source adapter is registered.
- Some firms' terms forbid automation; do not enable a check when terms forbid it.
- The imported “Due” value is typed as an ISO date.
- Imported links are mostly saved searches, not individual job postings.
- Points are not implemented; `point_events` is currently unused.
- Other monitoring and triage limits are in [Monitoring](docs/monitoring.md).

## Tests

All tests are offline. `tests/conftest.py` makes real network calls fail.
From the repository root in PowerShell, run the main environment suite:

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m pytest -q
```

For a clean environment, point to its Python executable and run the same suite:

```powershell
$env:PYTHONPATH = "src"
C:\path\to\clean-venv\Scripts\python.exe -m pytest -q
```

Tests needing local saved pages or the private firm list are skipped when those git-ignored files
are absent. CI runs four offline jobs: Windows 2025, macOS 15, and Ubuntu 24.04 on Python 3.12.8,
plus Ubuntu 24.04 on Python 3.12.3.

## Documentation

- [Usage](docs/usage.md): pages, stages, demo data, and importing a workbook.
- [Monitoring](docs/monitoring.md): request behavior, checks, terms, and limits.
- [Data model](docs/data_model.md): SQLite schema version 2.
- [Development](docs/development.md): layout, tests, CI, and contribution rules.
- [Triage contract](docs/triage_contract.md): source of truth for triage behavior.
- [Test matrix](docs/test_matrix.md): test coverage map and recorded suite counts.
