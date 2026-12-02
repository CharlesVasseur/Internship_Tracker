# Development

## Project layout

```text
src/tracker/
  schema.sql                 SQLite schema
  db.py, models.py           database setup and shared record vocabulary
  importer.py, service.py    Excel import and write operations
  queries.py, checks.py      read queries and automatic-result reconciliation
  monitor.py, check_all.py   one check and the confirmed bulk-check flow
  adapters/                  registered source adapters and result types
  triage/                    Fetcher, cache/replay, analyzers, and CLI
  ui/
    app.py                   Streamlit navigation and Check automated firms
    firms_page.py            Firms landing page
    firm_view.py             Overview, Application, Opportunities, Monitoring tabs
    todo_page.py             next actions and deadlines
    monitoring_page.py       automatic-check summary
    about_page.py            request explanation
    stage_markers.py         stage labels and colors
    page_origins.py          return navigation from a firm view
scripts/
  make_demo_db.py            synthetic database builder
  import_excel.py            Excel import command
tests/
  test_*.py                  offline tests and synthetic scenarios
docs/
  usage.md, monitoring.md, data_model.md, development.md
```

Other scripts support local survey summaries, cache replay, and capture export. Real firm data and
local captures belong only in the git-ignored locations described by the repository rules below.

## Tests and CI

Run from the repository root in PowerShell. Tests are offline; `tests/conftest.py` blocks real
network requests. No Streamlit page tests are required; check UI changes manually.

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m pytest -q

$env:PYTHONPATH = "src"
C:\path\to\clean-venv\Scripts\python.exe -m pytest -q
```

CI runs the same command in four jobs: Windows 2025 / Python 3.12.8, macOS 15 / Python 3.12.8,
Ubuntu 24.04 / Python 3.12.8, and Ubuntu 24.04 / Python 3.12.3. The workflow pins runner images,
Python versions, pytest, and action revisions; it does not run the triage tool or use secrets.

For a UI change, a short manual check should cover loading a synthetic database, opening the
relevant page, and checking the navigation back path. Do not start a live check for a UI test.

## Adding a triage scenario

Copy a synthetic scenario in `tests/fixtures/scenarios/`, update its page fixtures and expected
result from the contract, then run the offline suite. Keep expected results independent of the
implementation output. Do not use real firm names, URLs, or page captures in repository fixtures.

## Repository rules

- No firm-specific names or text in `src/`, `tests/`, `docs/`, `.github/`, or the README. Use
  synthetic `Example Firm` records and `example.test` hosts in examples.
- Keep personal data and real captures in git-ignored locations only; never commit them.
- Do not add a dependency without approval. Use Python's standard library and pytest; Streamlit is
  the planned UI dependency.
- Keep all tests offline. Do not scrape, browse, or contact websites as part of development checks.
- Never treat failed or blocked checks as evidence that no opening exists.
- Do not commit generated cache, survey, output, or database files.

## Build history

| Step | Short description | State |
|---|---|---|
| T1 | Triage vocabulary, result contract, and gate | Complete |
| T2 | Polite Fetcher, response cache, replay, and blocks | Complete |
| T3 | Listing, feed, structured-data, sitemap, vendor, and terms analyzers | Complete |
| T4 | Triage orchestration, budgets, resume, and CLI | Complete |
| T5 | Synthetic scenarios, offline tests, repository hygiene, and CI | Complete |
| T6 | First live triage run, replay comparison, and fetcher fixes | Complete |

## Historical and reference documents

- [Triage contract](triage_contract.md) is the source of truth for triage behavior.
- [T2 hand-off](t2_handoff.md), [T3 hand-off](t3_handoff.md), [T4 hand-off](t4_handoff.md),
  [T5 hand-off](t5_handoff.md), and [T6 hand-off](t6_handoff.md) are historical snapshots.
- [Survey template](survey_template.md) and [test matrix](test_matrix.md) are reference material.
- [Usage](usage.md), [Monitoring](monitoring.md), and [Data model](data_model.md) describe the
  current app and database.
