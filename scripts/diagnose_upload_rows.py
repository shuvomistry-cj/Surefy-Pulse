"""Show suspicious source rows for an upload job.

Examples:
    python scripts/diagnose_upload_rows.py --job-id 1
    python scripts/diagnose_upload_rows.py --job-id 1 --around-failed-chunk
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from app.extensions import db
from app.models import UploadJob, UploadJobError, UploadJobStatus


def _is_blank(value) -> bool:
    return value is None or str(value).strip() == "" or str(value).strip().casefold() in {"nan", "none"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--job-id", type=int, required=True)
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--around-failed-chunk", action="store_true")
    parser.add_argument("--test-naampy", action="store_true", help="Try to reproduce old naampy crashes row by row.")
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        job = db.session.get(UploadJob, args.job_id)
        if job is None:
            raise SystemExit(f"Upload job {args.job_id} not found.")
        if not job.stored_path or not Path(job.stored_path).is_file():
            raise SystemExit("Retained source file is missing.")

        print(f"Job {job.id}: {job.filename}")
        print(f"Status: {job.status.value}")
        print(f"Rows: {job.processed_rows:,} / {job.total_rows:,} processed")
        if job.failure_message:
            print(f"Failure message: {job.failure_message}")

        errors = db.session.query(UploadJobError).filter_by(upload_job_id=job.id).limit(args.limit).all()
        if errors:
            print("\nLogged row errors:")
            for error in errors:
                print(f"  Excel row {error.row_number}: {error.reason}")

        mapping = job.column_mapping or {}
        mobile_header = mapping.get("mobileNumber")
        name_header = mapping.get("fullName")
        if not mobile_header and not name_header:
            return

        path = Path(job.stored_path)
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            sheet = workbook.active
            headers = [str(value).strip() if value is not None else "" for value in next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))]
            mobile_index = headers.index(mobile_header) if mobile_header in headers else None
            name_index = headers.index(name_header) if name_header in headers else None

            start_excel_row = 2
            if args.around_failed_chunk and job.status == UploadJobStatus.FAILED and job.processed_rows < job.total_rows:
                start_excel_row = job.processed_rows + 2
                print(f"\nScanning unprocessed chunk from Excel row {start_excel_row:,}...")
            else:
                print("\nScanning full sheet...")

            missing_mobile = []
            suspicious_name = []
            for excel_row, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
                if excel_row < start_excel_row:
                    continue
                mobile = row[mobile_index] if mobile_index is not None and mobile_index < len(row) else None
                name = row[name_index] if name_index is not None and name_index < len(row) else None
                if mobile_index is not None and _is_blank(mobile):
                    missing_mobile.append((excel_row, mobile, name))
                if name_index is not None and (name is not None and not isinstance(name, str)):
                    suspicious_name.append((excel_row, type(name).__name__, repr(name), mobile))
                if len(missing_mobile) >= args.limit and len(suspicious_name) >= args.limit:
                    break

            print(f"\nMissing mobile rows, first {args.limit}:")
            for excel_row, mobile, name in missing_mobile[:args.limit]:
                print(f"  Excel row {excel_row}: mobile={mobile!r}, fullName={name!r}")
            if not missing_mobile:
                print("  None found.")

            print(f"\nNon-text Full Name rows, first {args.limit}:")
            for excel_row, name_type, name_repr, mobile in suspicious_name[:args.limit]:
                print(f"  Excel row {excel_row}: fullName={name_repr} ({name_type}), mobile={mobile!r}")
            if not suspicious_name:
                print("  None found.")

            if args.test_naampy and name_index is not None:
                try:
                    from naampy import predict_fn_gender
                except Exception as exc:
                    print(f"\nCould not import naampy: {type(exc).__name__}: {exc}")
                    return
                print("\nTesting old naampy predictor row by row...")
                found = 0
                for excel_row, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
                    if excel_row < start_excel_row:
                        continue
                    name = row[name_index] if name_index < len(row) else None
                    try:
                        predict_fn_gender([name])
                    except Exception as exc:
                        mobile = row[mobile_index] if mobile_index is not None and mobile_index < len(row) else None
                        print(f"  Excel row {excel_row}: fullName={name!r}, mobile={mobile!r}, error={type(exc).__name__}: {exc}")
                        found += 1
                        if found >= args.limit:
                            break
                if found == 0:
                    print("  No row-by-row naampy crash reproduced in this scan.")
        finally:
            workbook.close()


if __name__ == "__main__":
    main()
