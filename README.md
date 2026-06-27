# Surefy Master Pulse Database

Milestones 1-5 of the 300M+ row Flask/PostgreSQL contact ingestion and query platform described in `SPEC.md`.

## What is included

- Flask application factory with modular `upload`, `mapping`, `processing`, `history`, `filter`, and `settings` blueprints.
- Five routable navigation pages.
- PostgreSQL-first SQLAlchemy schema and Alembic migrations.
- Indexed, non-unique pincode reference table so one pincode can retain multiple locality candidates.
- Set-based pincode seeding through PostgreSQL `COPY`; there are no row-by-row ORM inserts.
- Streaming upload validation, 25-row preview, exact/alias auto-mapping, required-field validation, and persisted job configuration.
- Shared pandas transformation pipeline covering every Section 5-8 clean, derive, normalize, and pincode-enrichment rule.
- Gender inference fallback chain: mapped gender first, then `naampy`, then `gender-guesser`, then `UNKNOWN`.
- Celery/Redis worker orchestration with configurable 1-30-way range splitting, live counters/ETA, and between-batch cancellation.
- PostgreSQL `COPY` staging followed by `INSERT ... ON CONFLICT ("mobileNumber") DO UPDATE` for batch upserts.
- Upload merge policy: duplicate mobiles are merged to one row; existing contacts are changed only for fields whose mapping-row Update Info dropdown is set to `Update existing`.
- Upload history with raw-file preview, row-error drill-down, and safe deletion.
- Allow-listed filtering with exact counts, 25-row keyset pages, and streaming CSV exports.
- Count-only Dashboard with cached aggregate stats and a Refresh button for exact current PostgreSQL counts.
- Settings for default worker count, default country code, reusable tag management, and the temporary reset-database tool.
- Verification Module for admin-triggered mobile-number verification against the Surefy API, with start/stop controls, status counts, retry-safe API error handling, and persistent job counters.
- Synthetic large-file generation and transform-throughput load-test scripts for Milestone 5 tuning.

## Local setup

Use Python 3.11. The specification-mandated `naampy` currently depends on a TensorFlow line that is not available for Python 3.14.

1. Create and activate a Python 3.11 virtual environment, then install dependencies:

   ```powershell
   py -3.11 -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Configure the already-installed local PostgreSQL service. This prompts for the password you chose for the PostgreSQL `postgres` administrator, creates the application role/database, writes `.env`, runs all migrations, and seeds `pincode.csv`:

   ```powershell
   python scripts/setup_local.py
   ```

3. If you already had the app running before Milestone 5, apply the new settings/cache migration:

   ```powershell
   flask --app run.py db upgrade
   ```

4. Verify the complete local setup:

   ```powershell
   flask --app run.py doctor
   ```

5. Run the web application:

   ```powershell
   flask --app run.py run --debug
   ```

   Open `http://127.0.0.1:5000/raw-data-processing`.

The local setup enables eager processing so the sample flow works without Redis. In local eager mode, processing runs in a background thread so the browser can poll live progress counters while a job is running.

For parallel production-style processing, set `CELERY_TASK_ALWAYS_EAGER=false`, start Redis, and then start a Celery worker. The pool may be 30 because each job dispatches no more tasks than its selected worker count:

```powershell
celery -A app.celery_app.celery worker --loglevel=INFO --concurrency=30
```

For Windows-only Celery development, use `--pool=solo`; use Linux workers for production parallelism.

To reseed only the lookup table later:

```powershell
flask --app run.py seed-pincodes --csv-path pincode.csv --replace
```

## Verification

```powershell
python -m pytest
```

## Milestone 5 load-test helpers

Generate a synthetic CSV:

```powershell
python scripts/generate_synthetic_upload.py --rows 100000 --output instance/loadtests/synthetic_100k.csv
```

Include periodic duplicate mobile numbers to verify dedupe behavior:

```powershell
python scripts/generate_synthetic_upload.py --rows 100000 --duplicate-every 1000 --output instance/loadtests/synthetic_100k_dupes.csv
```

Measure transform/enrichment throughput without inserting into PostgreSQL:

```powershell
python scripts/load_test_pipeline.py instance/loadtests/synthetic_100k.csv --batch-size 10000
```

## Scale guardrails already encoded

- `mobileNumber` is uniquely indexed at the database layer.
- Common Section 9 filter fields have B-tree indexes.
- `BIGINT` IDs provide stable cursor/keyset pagination.
- Worker count is constrained to 1-30, defaulting to 10.
- Pincode loading uses a staging `COPY` plus a set-based insert.
- Uploaded CSV files are streamed in pandas chunks; XLSX files use openpyxl read-only row iteration.
- Processing code never performs per-row ORM inserts.
- Duplicate `mobileNumber` values are counted separately from dropped rows and merged before upsert so a 10,000-row chunk is not rejected by PostgreSQL cardinality rules.
- Existing rows are protected by default; selected columns can be replaced per upload through the mapping grid's `Ignore existing` / `Update existing` dropdowns.
- Verification Module only checks `UNVERIFIED` contacts with `checkedVerification=false`; successful name matches update `fullName`, set `status=SEMI_VERIFIED`, and mark the contact checked. API/network failures are logged and left retryable.
- Upload history tracks inserted, updated, duplicate, and dropped counts separately.
- Progress and cancellation flags use Redis when available, while final and batch counters remain durable in PostgreSQL.

The initial migration deliberately uses PostgreSQL types such as JSONB and native enums. PostgreSQL, not SQLite, is the supported production database engine.
