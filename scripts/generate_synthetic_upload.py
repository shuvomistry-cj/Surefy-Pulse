"""Generate large upload CSVs for Milestone 5 pipeline load tests.

Example:
    python scripts/generate_synthetic_upload.py --rows 1000000 --output instance/loadtests/synthetic_1m.csv
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


DISTRICTS = [
    ("Chittoor", "Andhra Pradesh", "517001"),
    ("East Godavari", "Andhra Pradesh", "533101"),
    ("Bengaluru Urban", "Karnataka", "560001"),
    ("Hyderabad", "Telangana", "500001"),
    ("Pune", "Maharashtra", "411001"),
]
GENDERS = ["M", "F", "UNKNOWN"]


def generate(path: Path, rows: int, duplicate_every: int = 0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "Mobile Number",
            "Full Name",
            "Full Address",
            "Email Id",
            "DOB",
            "Gender",
            "Company Name",
            "Designation",
        ])
        for index in range(rows):
            district, state, pincode = DISTRICTS[index % len(DISTRICTS)]
            mobile_seed = index if not duplicate_every or index % duplicate_every else index - 1
            mobile = f"9{mobile_seed % 10_000_000_00:09d}"
            name = f"Test User {index}"
            address = f"{index % 900 + 1}-A,!Main Street,!{district}!{state}!{pincode}"
            writer.writerow([
                mobile,
                name,
                address,
                f"user{index}@example.com",
                "01/01/1990",
                GENDERS[index % len(GENDERS)],
                "Surefy Test Co",
                "Engineer",
            ])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=100_000)
    parser.add_argument("--output", type=Path, default=Path("instance/loadtests/synthetic_100k.csv"))
    parser.add_argument(
        "--duplicate-every",
        type=int,
        default=0,
        help="Optional duplicate cadence to verify mobileNumber dedupe handling, e.g. 1000.",
    )
    args = parser.parse_args()
    generate(args.output, args.rows, args.duplicate_every)
    size_mb = args.output.stat().st_size / 1024 / 1024
    print(f"Wrote {args.rows:,} rows to {args.output} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
