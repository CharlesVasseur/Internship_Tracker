# Data model

The SQLite schema is version **2** (`tracker.db.SCHEMA_VERSION`). `tracker.db.init_db` creates the
schema and migrates older supported databases. Version 2 adds the `opportunities.deadline` column
when it is missing, then records the schema version in SQLite's `user_version`.

## firms

One row represents a firm office within a profile. `(profile, name, country, city)` is unique;
`(profile, employer_key)` is indexed for grouping offices.

| Column | Meaning |
|---|---|
| `profile`, `name`, `country` | Required profile, firm name, and office country. |
| `employer_key`, `city` | Grouping key and office city. |
| `category`, `actuarial_depth`, `role_types`, `priority` | Classification and review priority; priority is P1–P4. |
| `careers_url`, `source_type` | Saved link and optional type: `search_link`, `direct_posting`, or `careers_page`. |
| `source_config` | JSON text for an automatic source configuration. |
| `monitoring` | `manual` by default, or `automated`. |
| `eligibility`, `internship_type`, `language_fit`, `opening_window`, `work_authorisation` | User-maintained firm details. |
| `notes`, `last_verified` | Notes and last manually verified date. |
| `last_successful_check`, `last_check_status` | Most recent successful check time and most recent check status. |

The current source configuration contains the adapter name, listing URL, API URL template,
`first_api_page`, `max_pages`, and the terms record (`url`, `reading`, `reviewed_on`, and optional
note). Terms readings accepted for automatic monitoring are `silent` and `permission_granted`.

## opportunities

Automatic listings and manually entered opportunities are stored together. Automatic opportunities
are identified by a source ID or stable fingerprint. Manual opportunities use a fingerprint starting
with `manual:`; automatic reconciliation excludes those rows.

| Column | Meaning |
|---|---|
| `firm_id` | Required reference to the owning firm. |
| `source_job_id`, `fingerprint` | Source identity and deduplication identity. The pair `(firm_id, fingerprint)` has a unique index. |
| `title`, `location`, `url`, `description_text`, `language` | Listing details. |
| `first_seen`, `last_seen`, `missing_count` | Observation history and consecutive successful missing count. |
| `state` | `Open`, `Upcoming`, `Closed`, `No match`, or `Needs review`; defaults to `Needs review`. |
| `is_internship`, `role_family`, `season`, `duration`, `eligibility_flags` | Optional classification fields. |
| `evidence` | Short evidence associated with an automatic check. |
| `deadline` | Optional deadline date. |

An automatic check records successful listings and missing counts. Three consecutive successful
checks without a listing close it. Failed or blocked checks do not change opportunities; manual
opportunities are not reconciled, and `No match` is not changed by automatic checks.

## applications

An application belongs to a firm and may optionally refer to one opportunity.

| Column | Meaning |
|---|---|
| `firm_id`, `opportunity_id` | Required firm reference and optional opportunity reference. |
| `stage` | One of the eight application stages; defaults to `To research`. |
| `submitted_date` | Date the service first changes an application to `Applied`. |
| `next_action`, `next_action_date` | Reminder text and optional date. |
| `priority_override` | Optional P1–P4 priority. |
| `links`, `notes` | Related links and legacy notes; new progress notes are activities. |

The stages, in order, are `To research`, `Contacted`, `Applied`, `Online assessment`,
`Online interview`, `In-person interview`, `Offer`, and `Rejected`.

## activities

Each activity belongs to an application and stores `type`, `date`, `notes`, and `outcome`.
The service writes `application_created`, `stage_change`, and `note` activity types.

## checks

One row records a manual or automatic check of a firm.

| Column | Meaning |
|---|---|
| `firm_id`, `started_at`, `finished_at` | Firm reference and check timestamps. |
| `result` | Required typed result: `ok`, `empty`, `failed`, or `blocked`. |
| `http_status`, `n_results` | Optional response status and count of successful listings. |
| `error`, `evidence_snippet` | Error detail or short evidence. |

The `checks` and `opportunities` tables are in active use by the check and service code.

## point_events

The table reserves `event_type`, optional `application_id` and `firm_id`, unique
`idempotency_key`, `points`, and `created_at` for scoring events. **Points are not implemented;
`point_events` is unused.**

## Relations and indexes

- Firms have applications, opportunities, and checks.
- Applications can refer to an opportunity and have activities.
- A point event may refer to an application or firm.
- `idx_firms_profile_employer_key` groups firm offices.
- `idx_opportunities_identity` prevents duplicate opportunity fingerprints for a firm.
