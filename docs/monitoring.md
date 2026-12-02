# Monitoring and requests

## What a check does

An automatic check fetches the configured listing and its paged results. A successful result updates
the firm's check record and reconciles automatic opportunities. A newly seen listing starts as
**Needs review**. If a listing is absent from three consecutive successful checks, its state becomes
**Closed**.

A failed or blocked check is recorded, but changes no opportunity. Manually entered opportunities
(identified by a `manual:` fingerprint) are not touched by automatic checks. An opportunity in
**No match** is never automatically changed to another state.

## Terms review

Before enabling an automatic source, a person records the terms reading as `silent` or
`permission_granted`. If the terms say automated access is forbidden, the service refuses to enable
the source. Triage may report `flagged`, `not_flagged`, or `not_assessed`; a flag is not a clearance,
and `not_flagged` does not mean permission.

## Polite requests

The app's **Check now** and **Check automated firms** actions, and the triage tool, are started by a
person. App checks and triage use the same `Fetcher` implementation. It reads `robots.txt` before
requesting a page, uses GET only, paces requests at no more than about 1 request per second per
host, and stops on 401, 403, or 429. TLS certificate verification is never disabled. The User-Agent names the project
and includes a contact address. To request exclusion, contact the author through the repository's
issue tracker.

A check of the one supported site typically takes about 8 requests. The code allows at most 30 API
list pages by default, plus the listing request and `robots.txt` (32 request targets before retries or
redirects). A retryable failed request may be retried up to twice, and redirects can add requests, so
there is no fixed total-request cap. The page limit is stored in each source configuration.

At least 30 minutes separate automatic checks of the same firm. The cooldown compares naive local
times; a manually recorded “I checked this page today” entry does not count toward this automatic
cooldown. For the app's bulk action, set `TRACKER_CONTACT`, wait until a firm is eligible, and use a
non-demo database. The individual **Check now** action reports a missing contact as an error; it
does not have the bulk action's demo-filename disable.

## App check environment

- `TRACKER_CONTACT` supplies the contact used by the app's User-Agent. Without it, automatic checks
  do not send a request.
- `TRACKER_CACHE_DIR` optionally enables a response cache for live app checks.
- The app uses `data/tracker.db` unless `TRACKER_DB` selects another SQLite database.

## Triage tool and offline replay

The triage tool uses the same polite Fetcher class as the app and has a live mode and an offline
replay mode. Replay reads only the existing response cache and makes no network requests.

```powershell
$env:PYTHONPATH = "src"
python -m tracker.triage --input survey_input.csv --replay
python -m tracker.triage --input survey_input.csv --resume
python -m tracker.triage --input survey_input.csv --contact <contact-address>
```

`--input` is required. `--replay` reads the `triage_cache` cache by default; `--cache-dir` selects
another cache. A live run needs `--contact` or `SURVEY_CONTACT`. `--resume` continues an existing
output file; output defaults to `triage_output.jsonl` and is not overwritten. Do not run a live
command unless you intend to start a check.

The old `scripts/source_survey.py` was an early one-off survey script and did not honour
`Crawl-delay`. It is historical material, not the current check path.

## Limits

- One paged-card adapter is registered. Its default `max_pages` is 30 and is stored in the source
  configuration; changing that stored value changes the page allowance.
- The adapter makes at most 30 API-page fetches by default, but retries and redirects mean there is
  no enforced total-request cap.
- With the default configuration, the theoretical upper bound is 3,906 transport attempts:
  `31 × ((6 page URLs × 3 attempts) + (6 page origins × 6 robots URLs × 3 attempts))`.
  This assumes every adapter fetch reaches its default page limit, each page URL uses a new origin,
  every redirect limit is reached, and each GET uses all three attempts. In general the derived
  bound is `126 × (max_pages + 1)`; it is not a request budget enforced by the check.
- The 30-minute cooldown is only between automatic checks and compares naive local datetimes.
- Several firms forbid automation. A recorded permission or silent reading is a human assessment,
  not a legal determination.
- The source URL/configuration must be maintained by a person. A failed or blocked check is not
  evidence that no opening exists.

See [Usage](usage.md) for the UI and [Development](development.md) for offline tests.
