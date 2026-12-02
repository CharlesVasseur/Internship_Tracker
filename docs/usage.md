# Usage

## Start the app and choose a database

From the repository root, set `TRACKER_DB` to the SQLite file to use, then start Streamlit:

```powershell
$env:PYTHONPATH = "src"
$env:TRACKER_DB = "data/demo.db"
python -m streamlit run src/tracker/ui/app.py
```

When `TRACKER_DB` is unset, the app opens `data/tracker.db`. It creates or migrates that database
to the supported schema version when it opens it.

## Demo database and safe experiments

Create a synthetic demo database with `python scripts/make_demo_db.py --db data/demo.db`. The
script uses synthetic data and refuses to overwrite an existing file unless `--force` is supplied.
The app disables the **Check automated firms** action when the database filename is `demo.db`.

To try changes, first make a copy of the database you intend to use, then point `TRACKER_DB` at
that copy. Do not experiment on the only copy of your records.

## Pages and firm details

- **Firms** lists and filters firms. Select a row to open its detail view.
- **To do** combines next actions and opportunity deadlines.
- **Monitoring** lists firms configured for automatic checks and their latest check result.
- **About** explains the tool's requests.
- The firm view has **Overview**, **Application**, **Opportunities**, and **Monitoring** tabs.
- **Back** returns to the list or page from which the firm was opened.

## Application stages

Stages appear in this order. The marker colors are labels used in the Firms table.

| Stage | Meaning | Marker |
|---|---|---|
| To research | Not yet contacted or formally applied to. | None |
| Contacted | Informal outreach (for example, to a recruiter or alumni, or a spontaneous email) without a formal application. | Blue |
| Applied | A formal application has been submitted. | Green |
| Online assessment | An online assessment stage. | Yellow |
| Online interview | An online interview stage. | Yellow |
| In-person interview | An in-person interview stage. | Yellow |
| Offer | An offer has been made. | Purple |
| Rejected | The application was rejected. | Red |

When the UI changes an application to **Applied** for the first time, the service sets
`submitted_date` to the date of that change. An imported stage does not by itself populate this
field.

## Import your own Excel workbook

Run the import command from the project root. It needs a `Tracker` sheet and the required headers
listed by the importer; the careers link is read from the hyperlink target of the
`Application link / contact` cell, not from its displayed text.

```powershell
python scripts/import_excel.py --xlsx <workbook.xlsx> --db data/tracker.db --profile default
```

The import creates firms and initial applications for new rows. Existing firms are skipped on a
repeat import, so the import is safe to run twice for the same profile.

## Check buttons

Set `TRACKER_CONTACT` before starting the app; automatic checks also require an eligible firm past its 30-minute cooldown.
**Check automated firms** is disabled when the database filename is `demo.db`; **Check now (automatic)** is not disabled by that filename and reports a missing contact as an error.
See [Monitoring](monitoring.md) for request behavior, eligibility, and the offline triage tool.
