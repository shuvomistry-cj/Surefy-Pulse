# Build Progress

## Source validation

- [x] Read `SPEC.md` fully; Section 5 is treated as the schema contract.
- [x] Inspected `Sample Raw Data.xlsx`: 12 columns, 499 data rows (`A1:L500`). Confirmed aliases such as `Mobile Number`, `Full Name`, `Full Address`, `Email Id`, `DOB`, `Gender`, `Company Name`, and `Designation`.
- [x] Confirmed real addresses contain `!`, repeated empty segments (`!,!`), and dot placeholders (`!.!`). Section 6's separator normalization works, with empty/dot-only segments to be discarded during Milestone 3 cleaning.
- [x] Inspected `pincode.csv`: 154,797 rows. Actual headers are `locality,pincode,Taluk,Districtname,statename`, not the lowercase names described in Section 7. The seed script maps this real layout without modifying the CSV.
- [x] Confirmed 19,100 distinct pincodes; 17,206 have multiple rows (up to 61). The real file also has taluk disagreements for some pincodes, contrary to Section 7's uniqueness assumption. CSV row order is preserved so the mandated "first matching row" fallback is deterministic.
- [x] Spreadsheet inspection tooling was attempted first but could not start in the Windows sandbox; source inspection continued read-only against the XLSX Open XML package and CSV.

## Milestone 1 — Foundations

**Status: complete and verified against local PostgreSQL 18.**

- [x] Flask application factory and modular blueprints.
- [x] Five routable navigation pages: Dashboard, Raw Data Processing, Upload History, Filter Data, Settings.
- [x] SQLAlchemy models and Alembic migration for `master_contacts`, `pincode_lookup`, `upload_jobs`, `upload_job_errors`, and `tags`.
- [x] Unique indexed `mobileNumber` deduplication key and Section 9 filter indexes.
- [x] Bulk PostgreSQL pincode seed script using `COPY` into a staging table, then one set-based normalized insert.
- [x] Tests for routes, schema invariants, and real pincode headers.
- [x] Initial migration compiled successfully to PostgreSQL SQL.
- [x] Both migrations applied to local `surefypulse`; 154,797 pincode rows seeded.

## Milestone 2 — Upload, Preview & Mapping UI

**Status: complete and locally verified.**

- [x] `.xlsx`/`.csv` streaming upload with 100 MB request limit and content validation.
- [x] 1,000,000-row hard limit with read-only/chunk-friendly source inspection.
- [x] First-25-row preview in a collapsible, horizontally scrollable panel.
- [x] Section 5 mapping schema with normalized exact/alias auto-mapping and manual overrides.
- [x] Derived-field checkboxes, required mapping validation, and live mapped-field counter.
- [x] Job-wide status, profile type, tag, badges, address type, country code, and 1–30 worker configuration.
- [x] Mapping and job options persisted in `upload_jobs` through migration `0002_processing_contract`.
- [x] XHR upload progress and validated Start Processing gate.

## Milestone 3 — Processing Pipeline

**Status: complete and verified with a real local database import.**

- [x] Shared importable pandas pipeline used independently of Celery.
- [x] Name splitting with one/two/multi-token and embedded-title handling.
- [x] Gender normalization plus lazy `naampy` fallback; title derivation from resolved gender.
- [x] Full address normalization, punctuation-placeholder removal, house/street extraction, and six-digit pincode extraction.
- [x] Deterministic pincode enrichment: locality address match with first-CSV-row fallback and first-row administrative values.
- [x] Date, salary, experience, and JSON history normalization.
- [x] Missing required values dropped and bulk-recorded in `upload_job_errors`.
- [x] Celery coordinator splits each job into at most its configured worker count; workers process tunable 10,000-row batches.
- [x] Redis live progress/ETA and cancellation checks between batches, with durable PostgreSQL counters.
- [x] PostgreSQL temp-table `COPY` plus set-based conflict upsert; no row-by-row ORM inserts in the pipeline.
- [x] Cancel confirmation and partial-save semantics.
- [x] 27 tests pass, including the first 25 rows of `Sample Raw Data.xlsx`, service-health reporting, and actionable database-failure responses; both migrations compile to PostgreSQL SQL.
- [x] Full `Sample Raw Data.xlsx` flow completed in local mode: 499 processed, 499 saved, 0 dropped; enriched contacts verified in `master_contacts`.

## Milestone 4 — Upload History & Filter Data

**Status: complete and locally verified.**

- [x] Database-backed upload history with job status and processing counters.
- [x] First-25-row retained raw-file preview and per-row error drill-down.
- [x] Safe history deletion that preserves imported master contacts.
- [x] Allow-listed AND/OR filter builder with exact filtered counts.
- [x] First-25-row preview using `BIGINT id` keyset pagination; no `OFFSET` queries.
- [x] Durable, streaming background CSV exports via `export_jobs`.
- [x] Migration `0003_export_jobs` applied and verified against 499 local contacts.

## Milestone 5 — Dashboard, Settings & Polish

**Status: complete and locally verified.**

- [x] Dashboard count-only view with total master contacts, top districts, top states, gender counts, status counts, and profile-type counts.
- [x] Dashboard stats are cached in `app_settings` so the page can render quickly; Refresh forces exact current PostgreSQL counts and the page periodically reloads cached/fresh stats.
- [x] Settings worker defaults for new upload jobs: default worker count and country code.
- [x] Settings tag management: add reusable tags and delete tags from the master tag list.
- [x] Temporary Settings reset keeps schema/pincode/settings defaults, deletes contacts/uploads/errors/tags/exports, and clears the dashboard stats cache.
- [x] Local eager processing now runs in a background thread so the Raw Data Processing progress panel can show live processed/saved/dropped counters instead of appearing only after completion.
- [x] Bulk upsert hardening: duplicate `mobileNumber` values inside the same 10,000-row batch no longer fail the whole chunk; latest row wins and duplicate rows are logged as errors.
- [x] Synthetic load-test generator and transform-throughput timing script added under `scripts/`.
- [x] Migration `0004_app_settings` applied locally; 37 tests pass.

## Deviations

- None from the required architecture. The seed loader adapts to the real pincode header names as requested.
- Runtime is pinned to Python 3.11 because `naampy`/TensorFlow cannot resolve on the workstation's Python 3.14 installation.
- Browser automation could not start in the managed Windows sandbox; the live page returned HTTP 200 with all wizard panels present, and UI/API behavior is covered by Flask integration tests.

## Post-Milestone 5 improvements

- [x] Improved gender inference coverage:
  - mapped Gender values are still trusted when valid;
  - mapped blank/invalid/unknown Gender values now fallback to name inference;
  - name inference now chains `naampy` first, then `gender-guesser`, then `UNKNOWN`;
  - `mostly_male`/`mostly_female` outputs normalize to `MALE`/`FEMALE`.
- [x] Added regression tests for fallback behavior; 40 tests pass.
- [x] Improved duplicate/existing-contact merge behavior:
  - exact duplicate mobile count is calculated for each upload after mapping is known;
  - duplicates are counted separately from dropped/error rows;
  - duplicate rows in the same batch are merged by keeping the row with the most populated fields and filling its nulls from the duplicate rows;
  - existing DB rows are ignored/protected by default;
  - each mapping row has an `Ignore existing` / `Update existing` dropdown for column-specific replacement;
  - only selected `Update existing` fields can overwrite existing DB values, and only with non-empty uploaded values;
  - upload history and live progress now show inserted, updated, duplicate, and dropped counts separately.
- [x] Added Verification Module:
  - new navigation page and APIs: `GET /verification/dashboard`, `POST /verification/start`, `POST /verification/stop`, `GET /verification/status`;
  - contact fields `checkedVerification`, `verificationCheckedAt`, `verifiedNameUpdatedAt`;
  - persistent counters in `app_settings`: cron run count, name updated count, job status, start/stop timestamps, last error;
  - API error log table `verification_api_errors`;
  - background worker processes unverified, unchecked mobile records one by one;
  - successful API `fullName` response updates `fullName`, sets status to `SEMI_VERIFIED`, marks checked, and increments counters;
  - missing name response marks checked but leaves status `UNVERIFIED`;
  - network/API failures are logged, counted separately, skipped for the current run, and left unchecked for retry later;
  - dashboard now shows one primary eligible-row count plus `Total Number Checked`, `Total Rows Updated`, and `API Error count`.
