import argparse
import csv
import os
from dataclasses import dataclass
from pathlib import Path

import psycopg


ACTUAL_HEADERS = ("locality", "pincode", "taluk", "districtname", "statename")


@dataclass(frozen=True)
class SeedResult:
    inserted_rows: int
    rejected_rows: int


def validate_headers(csv_path: Path) -> tuple[str, ...]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source)
        try:
            headers = tuple(value.strip().lower() for value in next(reader))
        except StopIteration as exc:
            raise ValueError("pincode CSV is empty") from exc
    if headers != ACTUAL_HEADERS:
        raise ValueError(
            f"Unexpected pincode headers: {headers!r}. Expected the real-file layout {ACTUAL_HEADERS!r}."
        )
    return headers


def normalize_database_url(database_url: str) -> str:
    return database_url.replace("postgresql+psycopg://", "postgresql://", 1)


def seed_pincodes(database_url: str, csv_path: Path, replace: bool = False) -> SeedResult:
    csv_path = csv_path.resolve()
    validate_headers(csv_path)

    with psycopg.connect(normalize_database_url(database_url)) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM pincode_lookup")
            existing_rows = cursor.fetchone()[0]
            if existing_rows and not replace:
                raise RuntimeError(
                    f"pincode_lookup already contains {existing_rows:,} rows; use --replace to reseed"
                )
            if replace:
                cursor.execute("TRUNCATE TABLE pincode_lookup RESTART IDENTITY")

            cursor.execute(
                """
                CREATE TEMP TABLE pincode_stage (
                    source_order bigserial,
                    locality text,
                    pincode text,
                    taluk text,
                    district text,
                    state text
                ) ON COMMIT DROP
                """
            )
            with cursor.copy(
                "COPY pincode_stage (locality, pincode, taluk, district, state) "
                "FROM STDIN WITH (FORMAT CSV, HEADER TRUE)"
            ) as copy:
                with csv_path.open("r", encoding="utf-8-sig", newline="") as source:
                    while data := source.read(1024 * 1024):
                        copy.write(data)

            cursor.execute(
                """
                INSERT INTO pincode_lookup (pincode, locality, taluk, district, state)
                SELECT
                    btrim(pincode),
                    btrim(locality),
                    nullif(btrim(taluk), ''),
                    nullif(btrim(district), ''),
                    nullif(btrim(state), '')
                FROM pincode_stage
                WHERE btrim(pincode) ~ '^[0-9]{6}$'
                  AND nullif(btrim(locality), '') IS NOT NULL
                ORDER BY source_order
                """
            )
            inserted_rows = cursor.rowcount
            cursor.execute(
                """
                SELECT count(*) FROM pincode_stage
                WHERE btrim(pincode) !~ '^[0-9]{6}$'
                   OR nullif(btrim(locality), '') IS NULL
                """
            )
            rejected_rows = cursor.fetchone()[0]
    return SeedResult(inserted_rows=inserted_rows, rejected_rows=rejected_rows)


def main():
    parser = argparse.ArgumentParser(description="Bulk-load pincode.csv into PostgreSQL.")
    parser.add_argument("csv_path", nargs="?", type=Path, default=Path("pincode.csv"))
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    database_url = os.environ.get(
        "DATABASE_URL", "postgresql://surefy:surefy@localhost:5432/surefy_pulse"
    )
    result = seed_pincodes(database_url, args.csv_path, args.replace)
    print(f"Loaded {result.inserted_rows:,} rows; rejected {result.rejected_rows:,} rows.")


if __name__ == "__main__":
    main()
