# Assumptions

- `master_contacts.id` is a `BIGINT` surrogate primary key. The authoritative `mobileNumber` remains database-unique and is the deduplication/upsert key; `id` exists to support stable keyset pagination.
- PostgreSQL identifiers for Section 5 fields preserve the specification's camelCase names. Python model attributes use snake_case.
- The nullable `title` enum contains `MR`, `MRS`, `MS`, and `MX`; the spec explicitly names only `MR`/`MRS` and leaves the remaining values open.
- `upload_job_errors` stores `row_number`, `reason`, and optional JSONB `raw_data`, because Section 9 specifies the table's purpose but not its complete columns.
- `upload_jobs.stored_path` stores the filesystem/object-storage location required by Section 2; uploaded file bytes are never stored in PostgreSQL.
- The pincode seed rejects rows without a six-digit pincode or locality and reports the rejected count. It preserves multiple locality rows for each pincode.
- "First matching" pincode metadata means first in the source CSV. The seed preserves that order in `pincode_lookup.id`, which resolves real-file taluk disagreements deterministically while honoring Section 7.
- Python 3.11 is the supported runtime because the required `naampy` 0.6.1 dependency is constrained to TensorFlow versions unavailable on Python 3.14.
- During Milestone 3, address normalization will discard punctuation-only comma segments such as the real source file's `.` placeholder after applying the required `!`-to-comma normalization; retaining those placeholders would leave invalid address components.
- Rows whose mapped `fullAddress` or `countryCode` is blank are dropped and audited, just like missing mobile numbers, because all three fields are `REQUIRED`/non-null in Section 5.
- The selected worker count is enforced by splitting a job into at most that many long-lived range tasks. Each task processes tunable 10,000-row batches, which bounds memory and provides cancellation checkpoints.
