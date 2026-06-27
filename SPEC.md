# Surefy Master Pulse Database — Build Specification

**Project type:** Python / Flask backend + frontend, high-volume contact & address master-data platform — ingestion, cleaning, enrichment, storage, and filtered retrieval at 300M+ row scale.

**Reference files in project folder:**
- `Sample Raw Data.xlsx` — example of the messy raw input the mapping UI and cleaning pipeline must handle.
- `pincode.csv` — lookup table with columns `locality`, `taluk`, `district`, `state`, used to enrich address fields.

**Target scale:** 30 Crore+ (300,000,000+) master rows. Batch uploads up to 100 MB / 1,000,000 rows per file.

> **Design constraint to hold onto throughout the build:** every decision (schema, indexing, batching, worker count, file format) should be made with the 300M-row target in mind, not just the sample file size. Code that works fine at 10K rows but does a per-row DB round-trip will not survive at 1M-rows-per-job, let alone 300M total.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Tech Stack & Architecture](#2-tech-stack--architecture)
3. [Application Navigation & Pages](#3-application-navigation--pages)
4. [Raw Data Processing — Detailed Workflow](#4-raw-data-processing--detailed-workflow)
5. [Master Schema & Field Mapping Rules](#5-master-schema--field-by-field-mapping--transformation-rules)
6. [Address Cleaning & Parsing Logic](#6-address-cleaning--parsing-logic)
7. [Pincode-Based Enrichment](#7-pincode-based-enrichment-locality--taluka--district--state)
8. [Gender & Title Inference](#8-gender--title-inference)
9. [Database Schema & Performance Strategy](#9-database-schema--performance-strategy)
10. [Filter Data Page — Query Requirements](#10-filter-data-page--query-requirements)
11. [Non-Functional Requirements](#11-non-functional-requirements)
12. [Suggested Build Order](#12-suggested-build-order-milestones)

---

## 1. Project Overview

Build a Python/Flask web application that ingests large raw contact-data files (Excel/CSV), lets an operator map raw columns to a fixed master schema, then cleans, transforms, enriches, and bulk-loads the data into a single **master database** ("Surefy Master Pulse Database"). The database is expected to grow to **300 million+ rows** and must support fast, filterable lookups (single or multi-column filters) for downstream organizational use.

The system has two halves that must be designed together from day one because of the scale involved:

- **Ingestion pipeline** — upload → preview → column mapping → multi-worker clean/transform/enrich → bulk insert.
- **Query layer** — indexed, filterable retrieval across hundreds of millions of rows without full table scans.

### 1.1 Reference Data Provided

| File | Purpose |
|---|---|
| `Sample Raw Data.xlsx` | Example of the messy raw input. Use it to validate column auto-mapping and transformation logic during development. |
| `pincode.csv` | Reference lookup table: `locality`, `taluk`, `district`, `state` per pincode. Load into a fast indexed lookup (DB table or in-memory dict keyed by pincode) — do **not** re-read the CSV file per row. |

---

## 2. Tech Stack & Architecture

| Layer | Recommendation | Why |
|---|---|---|
| Backend framework | Flask (with Blueprints) | Keep routes modular: `upload`, `mapping`, `processing`, `history`, `filter`, `settings`. |
| Database | PostgreSQL | Native support for partitioning, parallel bulk loads (`COPY`), JSONB columns (needed for `previousCompany`/`previousDesignation`), strong indexing (B-tree, GIN, BRIN) at high row counts. |
| Background job processing | Celery + Redis (or RQ for a lighter footprint) | Required for multi-worker processing — each upload job is split into chunks processed by a configurable pool (default 10, max 30), with live progress and cancellation. |
| Live progress UI | Server-Sent Events (SSE) or WebSocket (Flask-SocketIO), polling fallback via REST | Needed for live upload %, row-processed counters, ETA, progress bars. |
| Data processing | pandas + numpy, chunked reads (`chunksize=`) for Excel/CSV | Avoid loading a 100MB / 1M-row file fully into memory at once; stream/chunk it. |
| Name → gender/title inference | `naampy` (`pip install naampy`) | Fallback when no gender column is mapped. |
| Frontend | Flask templates (Jinja2) + lightweight JS (vanilla or Alpine.js) + Bootstrap/Tailwind | Server-rendered shell with JS-driven progress bars, collapsible panels, AJAX calls to job APIs. |
| File storage (uploads) | Local disk / object storage (S3-compatible); DB stores metadata + path only | Never store raw uploaded files as blobs in PostgreSQL. |

### 2.1 High-Level Components

1. **Flask Web App** — serves UI, handles file upload (chunked/streamed), exposes REST + SSE endpoints for mapping, job control, progress, history, filter queries.
2. **Job Queue (Redis)** — holds processing jobs; each job split into row-range chunks.
3. **Worker Pool (Celery, default 10 / max 30, user-configurable before "Start Processing")** — each worker cleans/transforms/enriches a chunk and bulk-inserts it.
4. **PostgreSQL** — Master Table + Pincode Lookup Table + Job/Upload-History Tables.
5. **Pincode Reference Store** — `pincode.csv` pre-loaded into a Postgres lookup table (indexed on pincode) at app startup/migration time, not parsed at runtime.

---

## 3. Application Navigation & Pages

| Page | Purpose |
|---|---|
| **Dashboard** | Total rows in master DB, rows added today/this week, active/queued jobs, recent upload outcomes, quick links into Raw Data Processing and Filter Data. |
| **Raw Data Processing** | Full ingestion workflow — see Section 4. |
| **Upload History** | Log of every past upload job: filename, uploaded-by, timestamp, total rows, rows saved, rows dropped (with reason), worker count, duration, status (`Completed`/`Cancelled`/`Failed`), link to error report. |
| **Filter Data** | Query builder against the master table: one or more filters, AND/OR combination, pagination, export. |
| **Settings** | Default worker count, default country code, reusable `tag` list management (e.g. `tpsodl`, `ApEPDCL`, `PMSGY`), badge management, other system defaults. |

---

## 4. Raw Data Processing — Detailed Workflow

Build this as a wizard-style flow with collapsible panels for Preview and Mapping, in this exact order:

### Step 1 — Upload
- Accept `.xlsx` and `.csv`.
- Hard limits: max file size **100 MB**, max **1,000,000 rows** (10 Lakh) per upload job. Reject and clearly message the user if exceeded.
- Show a **live upload progress bar** (percentage + transferred/total size) while the file streams to the server.

### Step 2 — Preview (collapsible panel, default expanded)
- After upload, parse just the header row + first 25 data rows (not the whole file) and render in an expandable "Show Preview" panel.
- Lets the operator sanity-check the data before committing to a mapping.

### Step 3 — Column Mapping (collapsible panel)
- List every target field from the Master Schema (Section 5) next to a dropdown of the raw file's column headers.
- **Exact-name matches auto-map immediately** on load (case-insensitive, whitespace/punctuation-normalized comparison against the target field name/known aliases).
- Show a running counter, e.g. `3 of 15 Mapped`.
- For fields marked `AUTO`, also attempt fuzzy/alias matching (e.g. "Mobile", "Mob No", "Phone" → `mobileNumber`) and pre-select if confident; otherwise leave empty for manual selection.
- For fields marked `DERIVED`, show an auto-checked checkbox (operator can uncheck to skip) rather than a column dropdown, since these are computed from another mapped field.
- Mapping must complete (all `REQUIRED` fields resolved) before "Start Processing" is enabled.

### Step 4 — Worker Configuration
- Optional setting before "Start Processing": number of parallel workers for this job.
- **Default: 10 workers. Maximum: 30 workers.** If unchanged, job runs with 10.

### Step 5 — Start Processing & Live Stats
- On click, enqueue the job: split the file into row-range chunks distributed across the configured worker pool.
- Show a live panel: **Total Rows**, **Processed Rows**, progress bar (processed/total), **estimated time to completion** (derived from rows-processed-per-second so far, extrapolated to remaining rows).
- **Cancel** button → confirmation dialog ("Are you sure you want to cancel this processing job? Rows already saved will remain in the database.") before signalling workers to stop. Workers should check a job-status flag between batches so cancellation takes effect promptly without corrupting partially-written batches.

> **Throughput requirement:** the cleaning → transformation → enrichment → save pipeline must use bulk operations (chunked pandas processing + PostgreSQL `COPY` or multi-row `INSERT ... ON CONFLICT`) inside each worker — never row-by-row ORM inserts — or the 10-worker / 1M-row target will not be achievable in reasonable time.

---

## 5. Master Schema & Field-by-Field Mapping / Transformation Rules

This table is the **authoritative contract** for every column in the master table. Build the mapping UI, the cleaning pipeline, and the database migration directly from it.

**Legend:** `REQUIRED` = not-null field · `AUTO` = auto-map if a matching column exists · `MANUAL` = operator selects/enters · `DERIVED` = computed from another mapped field via an auto-checked checkbox.

### 5.1 Identity & Contact Fields

| Field | Type | Rule |
|---|---|---|
| `mobileNumber` | string(50) | `REQUIRED` `AUTO` — The unique key of the entire database. Map from the raw mobile-number column. **If a row has no resolvable mobile number, drop that row.** |
| `countryCode` | string(4) | `REQUIRED` — Checkbox "Auto-select Country Code" defaults to checked, pre-fills `+91` (India). Operator can uncheck and type a different code, or map from a raw column if present. |
| `carrierName` | string | `AUTO` — Mobile operator name. Auto-map if found; otherwise optional manual mapping or empty. |
| `email` | string | `AUTO` — Auto-map if found; otherwise optional manual mapping or empty. |

### 5.2 Name Fields

| Field | Type | Rule |
|---|---|---|
| `fullName` | string | `AUTO` — Auto-map if a clear match exists; otherwise show column dropdown for manual selection. |
| `firstName` | string | `DERIVED` — Auto-checked checkbox. Extract the **first** token of `fullName`. Example: `"Cristofer Lolan John"` → `firstName = "Cristofer"`. |
| `middleName` | string | `DERIVED` — Auto-checked checkbox. Extract the **middle** token(s) of `fullName`. Example: `"Cristofer Lolan John"` → `middleName = "Lolan"`. |
| `lastName` | string | `DERIVED` — Auto-checked checkbox. Extract the **last** token of `fullName`. Example: `"Cristofer Lolan John"` → `lastName = "John"`. |

> **Edge cases to handle explicitly:** single-token names (no middle/last), two-token names (no middle), titles embedded in the name (e.g. "Mr. Cristofer John"), and multiple-space/extra-whitespace input.

### 5.3 Demographic / Inferred Fields

| Field | Type | Rule |
|---|---|---|
| `gender` | enum(`MALE`,`FEMALE`,`OTHER`,`UNKNOWN`), default `UNKNOWN` | `DERIVED` — Auto-checked checkbox. If a gender column is mapped, normalize its values into the enum. **If no gender column is mapped/available, fall back to `naampy`** to predict gender from `firstName`/`fullName`. |
| `title` | enum (e.g. `MR`,`MRS`), nullable | `DERIVED` — Auto-checked checkbox. Derive from the resolved `gender` (including naampy-guessed gender) — Male → Mr, Female → Mrs, etc. |

### 5.4 Profile Fields

| Field | Type | Rule |
|---|---|---|
| `profilePicture` | string | Auto-map if found; otherwise optional manual mapping or empty. |
| `dateOfBirth` | date | Auto-map if found; otherwise optional manual mapping or empty. Normalize to a consistent date format regardless of source format(s). |
| `status` | enum(`VERIFIED`,`UNVERIFIED`,`SEMI_VERIFIED`), default `UNVERIFIED` | `MANUAL` — Operator picks one value for the whole import job (click-to-select, not per-row mapping). |
| `profileType` | enum(`PERSONAL`,`FREELANCER`,`PROFESSIONAL`,`BUSINESS`), default `PERSONAL` | `MANUAL` — Operator picks one value for the whole import job. |
| `tag` | string | `REQUIRED` `MANUAL` — Operator types a new tag or selects an existing one from the DB (e.g. `tpsodl`, `ApEPDCL`, `PMSGY`). Manage the master tag list in Settings. |
| `badges` | text | Nullable, manual. |

### 5.5 Address Fields

| Field | Type | Rule |
|---|---|---|
| `fullAddress` | string(255) | `REQUIRED` `AUTO` — Map from the raw address column, then run the **Address Cleaning** routine (Section 6) to strip stray `!` separators and normalize into comma-separated, properly spaced segments. |
| `street` | string(255) | `DERIVED` — Auto-checked checkbox. Extract the leading house/plot-number + street-name portion of the cleaned `fullAddress` (Section 6.2). Empty if not identifiable. |
| `houseNo` | string(100) | `DERIVED` — Auto-checked checkbox. Extract the leading numeric/alphanumeric house number token from the cleaned `fullAddress` (Section 6.2). Empty if not identifiable. |
| `postalCode` | string(100) | `DERIVED` — Auto-checked checkbox. Extract the first standalone **6-digit number** found in `fullAddress` (Section 6.3). |
| `locality` | string(100) | `DERIVED` — Resolved via the Pincode Enrichment lookup (Section 7) — only possible once `postalCode` is resolved. |
| `taluka` | string(100) | `DERIVED` — Resolved via the Pincode Enrichment lookup (Section 7). |
| `district` | string(100) | `DERIVED` — Resolved via the Pincode Enrichment lookup (Section 7). |
| `city` | string(100) | `DERIVED` — Always set equal to the resolved `district` value. |
| `state` | string(100) | `DERIVED` — Resolved via the Pincode Enrichment lookup (Section 7). |
| `country` | string(100) | Default `"India"`. |
| `addressType` | enum(`AADHAR`,`HOME`,`OFFICE`,`OTHER`), default `HOME` | `MANUAL` — Defaults to `HOME`; operator can change for the job. |

### 5.6 Social / Professional Fields

| Field | Type | Rule |
|---|---|---|
| `website` | string | Auto-map if found; otherwise optional/empty. |
| `facebook` | string | Auto-map if found; otherwise optional/empty. |
| `twitter` | string | Auto-map if found; otherwise optional/empty. |
| `currentSalary` | decimal(12,2) | Auto-map if found; otherwise optional/empty. |
| `totalExperience` | integer | Auto-map if found; otherwise optional/empty. |
| `currentCompany` | string | Auto-map if found; otherwise optional/empty. |
| `currentDesignation` | string | Auto-map if found; otherwise optional/empty. |
| `currentIndustry` | string | Auto-map if found; otherwise optional/empty. |
| `previousCompany` | jsonb | Auto-map if found; otherwise optional/empty. Store as JSON array if raw source has multiple historical entries. |
| `previousDesignation` | jsonb | Auto-map if found; otherwise optional/empty. Store as JSON array if raw source has multiple historical entries. |

### 5.7 System Fields

| Field | Type | Rule |
|---|---|---|
| `createdAt` / `updatedAt` | timestamp | Set automatically by the system on insert/update — no operator/mapping input. |

---

## 6. Address Cleaning & Parsing Logic

### 6.1 Full Address Normalization

Raw addresses arrive with `!` used inconsistently as a separator, inconsistent spacing, and no reliable comma structure.

```
Input:
2-42-6/24,!R.C.M. School Street,Alcot Gardens!rajamandry arban,!East Godavari!Andhra Pradesh!533101

Output (fullAddress):
2-42-6/24,R.C.M. School Street,Alcot Gardens,rajamandry arban,East Godavari,Andhra Pradesh,533101
```

**Rule:** replace every `!` with `,`, then collapse repeated/duplicate commas and surrounding whitespace into a single `,` with no leading/trailing spaces, and trim the final string.

### 6.2 Street & House Number Extraction

From the cleaned `fullAddress`, the leading segment(s) up to and including the first proper street-name segment form `street`; the leading numeric/plot-style token of that segment is `houseNo`.

```
fullAddress: 2-42-6/24,R.C.M. School Street,Alcot Gardens,rajamandry arban,East Godavari,Andhra Pradesh,533101

street  → "2-42-6/24,R.C.M. School Street"
houseNo → "2-42-6/24"
```

**Implementation approach:** split `fullAddress` on commas; the house number is the first token if it matches a pattern containing digits/hyphens/slashes (e.g. regex `^[0-9][0-9A-Za-z\-/]*$`); `street` is that token plus the following segment if the following segment reads as a street/road name. If no numeric leading token is found, leave `houseNo` empty.

### 6.3 Postal Code Extraction

Scan the comma-separated segments of `fullAddress` for a standalone 6-digit number (regex `\b\d{6}\b`) and use the first match as `postalCode`.

---

## 7. Pincode-Based Enrichment (locality / taluka / district / state)

Once `postalCode` is resolved for a row, look it up against the pre-loaded `pincode.csv` reference data (columns: `locality`, `taluk`, `district`, `state`):

| Field | Resolution rule |
|---|---|
| `taluka` | Taluk is unique per pincode — take the `taluk` value from the **first matching row** for that pincode. No further disambiguation needed. |
| `district` | District is unique per pincode — take the `district` value from the **first matching row**. No further disambiguation needed. |
| `state` | State is unique per pincode — take the `state` value from the **first matching row**. No further disambiguation needed. |
| `city` | Always set equal to the resolved `district`. |
| `locality` | A single pincode can map to **multiple localities**. Pull all candidate localities for that pincode, then: (1) if any candidate locality string appears as a substring/word-match inside `fullAddress`, use that one; (2) otherwise, fall back to the first candidate locality returned for that pincode. |

> **Performance note:** load `pincode.csv` once (app startup or a migration/seed script) into a PostgreSQL table indexed on `pincode` (or an in-memory dict if small enough), so every row lookup during a 1M-row processing job is an indexed point lookup — never a per-row CSV scan.

---

## 8. Gender & Title Inference

1. If a gender column is mapped in the raw data, normalize its values into the `gender` enum (`MALE`/`FEMALE`/`OTHER`/`UNKNOWN`), handling common variants (e.g. `M`/`F`, `male`/`female`).
2. If no gender column is present/mapped, use `naampy` (`pip install naampy`) to predict gender from the resolved name fields.
3. Once `gender` is resolved (from either source), derive `title` from it (e.g. `MALE → Mr`, `FEMALE → Mrs`) for rows where `title` wasn't already mapped from a raw column.

---

## 9. Database Schema & Performance Strategy

### 9.1 Core Tables

| Table | Purpose |
|---|---|
| `master_contacts` | The master table — one row per unique `mobileNumber`, holding every field from Section 5. |
| `pincode_lookup` | Seeded once from `pincode.csv`: `pincode`, `locality`, `taluk`, `district`, `state`. Indexed on `pincode`. |
| `upload_jobs` | One row per upload: filename, uploaded_by, started_at, finished_at, total_rows, processed_rows, saved_rows, dropped_rows, worker_count, status (`QUEUED`/`RUNNING`/`COMPLETED`/`CANCELLED`/`FAILED`), error_log_path. |
| `upload_job_errors` | Per-row error/skip reasons for a given job (e.g. "missing mobile number"), powers the Upload History error report. |
| `tags` | Reusable tag list managed from Settings. |

### 9.2 Indexing Strategy (critical at 300M+ rows)

- **Unique index** on `mobileNumber` — both the dedup key and primary lookup path. Use `INSERT ... ON CONFLICT (mobileNumber) DO UPDATE/NOTHING` for upserts during bulk load.
- **B-tree indexes** on commonly-filtered columns: `state`, `district`, `postalCode`, `tag`, `status`, `profileType`, `gender`.
- Consider **composite indexes** for frequent multi-filter combinations (e.g. `state + district`, or `tag + status`) once real filter-usage patterns are known.
- Consider **table partitioning** (e.g. by `state`, or hash-partitioned on `mobileNumber`) once row counts climb into the tens of millions.
- For the Filter Data page, use **keyset/cursor-based pagination** (`WHERE id > last_seen_id ORDER BY id LIMIT n`) rather than `OFFSET`-based pagination, since `OFFSET` degrades badly at high row counts.
- Run `ANALYZE`/auto-vacuum tuning appropriately given the constant high-volume insert pattern.

### 9.3 Bulk Load Strategy

- Each worker processes its assigned row-chunk fully in memory with pandas (clean → transform → enrich), then writes the resulting batch using PostgreSQL's `COPY` (fastest) or a multi-row parameterized `INSERT ... ON CONFLICT` in batches of a few thousand rows — never one row per transaction.
- Batch size should be tunable (e.g. 5,000–20,000 rows per batch) and benchmarked against real hardware.
- Each worker reports progress (rows processed so far) back to the job-status store (e.g. Redis) after each batch so the UI's live counters/ETA stay accurate without hammering the DB for status.

---

## 10. Filter Data Page — Query Requirements

- Operator can add one or more filter rows, each with: **field** (any master-table column), **operator** (equals, contains, starts with, in-list, range/date-range as applicable to field type), and **value**.
- Multiple filter rows combine with a chosen **AND/OR** logic.
- Results are paginated (keyset pagination, see Section 9.2) and exportable (e.g. CSV) — exports of large result sets should themselves run as a background job, not block the request.
- Build the underlying query dynamically but safely — parameterized queries only, no raw string concatenation, with an allow-list of filterable columns.

---

## 11. Non-Functional Requirements

| Concern | Requirement |
|---|---|
| Scale | Design schema/indexing/query patterns for 300,000,000+ total rows from the outset. |
| Upload limits | Max 100MB file size; max 1,000,000 rows per upload job. |
| Concurrency | Configurable parallel workers per job: default 10, max 30. |
| Cancellation | Mid-job cancel must be possible, with a confirmation prompt, and must not corrupt already-saved data. |
| Auditability | Every upload job and every dropped/erroring row must be logged and visible in Upload History. |
| Data integrity | `mobileNumber` uniqueness enforced at the database level, not just application logic. |
| Resumability (recommended) | If feasible, design jobs so a failed/cancelled job can be diagnosed from logs/error table without re-uploading. |
| Security | Validate file types/content on upload; parameterize all queries; sanitize all user-entered text fields (tags, badges, etc.). |

---

## 12. Suggested Build Order (Milestones)

**Milestone 1 — Foundations**
Flask app skeleton with the five nav pages (stub pages OK); PostgreSQL schema/migrations for `master_contacts`, `pincode_lookup` (seeded from `pincode.csv`), `upload_jobs`, `upload_job_errors`, `tags`.

**Milestone 2 — Upload, Preview & Mapping UI**
File upload with live progress; 25-row preview panel; auto + manual column mapping UI with the "X of Y mapped" counter; mapping persisted per job.

**Milestone 3 — Processing Pipeline**
Celery worker pool wired up; implement all Section 5–8 transformation/derivation/enrichment rules in a shared, testable pipeline module (so the same logic is unit-testable outside of Celery); bulk insert via `COPY`/batched upsert; live progress + ETA + cancel.

**Milestone 4 — Upload History & Filter Data**
Job history list + per-row error drill-down; Filter Data query builder with indexed, paginated, exportable results.

**Milestone 5 — Dashboard, Settings & Polish**
Dashboard stats; Settings (worker defaults, tag management); load-test the pipeline with large synthetic files approaching the 1M-row / 100MB limits; tune batch sizes/indexes based on real timings.

---

*This document is the authoritative build contract. Section 5 is the schema/mapping source of truth — keep it in sync with the actual database migration as the project evolves.*
