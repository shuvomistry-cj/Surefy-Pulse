"""Measure transform throughput against a large synthetic/raw source file.

This intentionally avoids inserting into PostgreSQL by default, so it is safe to
run repeatedly while tuning batch sizes before a full import trial.

Example:
    python scripts/load_test_pipeline.py instance/loadtests/synthetic_100k.csv --batch-size 10000
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from app import create_app
from app.extensions import db
from app.pipeline.enrichment import load_pincode_index
from app.pipeline.readers import iter_file_batches
from app.pipeline.transform import transform_chunk


MAPPING = {
    "mobileNumber": "Mobile Number",
    "fullName": "Full Name",
    "fullAddress": "Full Address",
    "email": "Email Id",
    "dateOfBirth": "DOB",
    "gender": "Gender",
    "currentCompany": "Company Name",
    "currentDesignation": "Designation",
}

DERIVED = [
    "firstName",
    "middleName",
    "lastName",
    "title",
    "street",
    "houseNo",
    "postalCode",
    "locality",
    "taluka",
    "district",
    "city",
    "state",
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--rows", type=int, default=None, help="Limit rows processed for a quick timing pass.")
    parser.add_argument("--batch-size", type=int, default=10_000)
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        database_url = db.engine.url.render_as_string(hide_password=False)
        pincode_index = load_pincode_index(database_url)
        total = saved = dropped = 0
        started = time.perf_counter()
        end = args.rows or 10**12
        for batch_start, raw in iter_file_batches(args.path, 0, end, args.batch_size):
            result = transform_chunk(
                raw,
                MAPPING,
                DERIVED,
                {"tag": "LOAD_TEST", "status": "UNVERIFIED", "profile_type": "PERSONAL", "address_type": "HOME"},
                pincode_index,
                source_row_start=batch_start + 2,
            )
            total += result.processed_rows
            saved += len(result.frame)
            dropped += result.dropped_rows
            if args.rows and total >= args.rows:
                break
        elapsed = max(time.perf_counter() - started, 0.001)
        print(f"Processed {total:,} rows in {elapsed:.2f}s ({total / elapsed:,.0f} rows/sec)")
        print(f"Transform output rows: {saved:,}; dropped rows: {dropped:,}; batch size: {args.batch_size:,}")


if __name__ == "__main__":
    main()
