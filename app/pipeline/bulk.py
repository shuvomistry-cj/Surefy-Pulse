from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from scripts.seed_pincodes import normalize_database_url

from .transform import MASTER_COLUMNS


JSON_COLUMNS = {"previousCompany", "previousDesignation"}


@dataclass(frozen=True)
class BulkWriteResult:
    saved_rows: int
    inserted_rows: int = 0
    updated_rows: int = 0
    duplicate_rows: int = 0


def _copy_value(column: str, value):
    if value is None or value is pd.NA or (isinstance(value, float) and pd.isna(value)):
        return None
    if column in JSON_COLUMNS:
        return Jsonb(value) if value is not None else None
    if isinstance(value, (str, int, float, Decimal, date, datetime)):
        return value
    return str(value)


def _has_value(value) -> bool:
    if value is None or value is pd.NA:
        return False
    try:
        if pd.isna(value):
            return False
    except (TypeError, ValueError):
        pass
    return value != ""


def _merge_duplicate_group(group: pd.DataFrame) -> pd.Series:
    value_counts = group.map(_has_value).sum(axis=1)
    merged = group.loc[value_counts.idxmax()].copy()
    for column in group.columns:
        if column == "mobileNumber" or _has_value(merged[column]):
            continue
        candidates = group[column][group[column].map(_has_value)]
        if not candidates.empty:
            merged[column] = candidates.iloc[0]
    return merged


def _dedupe_batch(frame: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    if frame.empty or "mobileNumber" not in frame:
        return frame, 0
    duplicate_count = int(frame.duplicated(subset=["mobileNumber"], keep="first").sum())
    if duplicate_count == 0:
        return frame, 0
    merged_rows = [
        _merge_duplicate_group(group)
        for _mobile_number, group in frame.groupby("mobileNumber", sort=False, dropna=False)
    ]
    return pd.DataFrame(merged_rows, columns=frame.columns), duplicate_count


def _update_columns_from_policy(update_policy: dict | None) -> tuple[str, ...]:
    policy = update_policy or {}
    allowed = set(MASTER_COLUMNS) - {"mobileNumber"}
    return tuple(
        column for column in MASTER_COLUMNS
        if column in allowed and str(policy.get(column, "IGNORE")).upper() == "UPDATE"
    )


def _bulk_upsert_contacts(cursor, frame: pd.DataFrame, update_columns: tuple[str, ...] = ()) -> tuple[int, int]:
    if frame.empty:
        return 0, 0
    quoted_columns = ", ".join(f'"{column}"' for column in MASTER_COLUMNS)
    cursor.execute("CREATE TEMP TABLE master_contacts_stage (LIKE master_contacts INCLUDING DEFAULTS) ON COMMIT DROP")
    with cursor.copy(f"COPY master_contacts_stage ({quoted_columns}) FROM STDIN") as copy:
        for row in frame.itertuples(index=False, name=None):
            copy.write_row([_copy_value(column, value) for column, value in zip(MASTER_COLUMNS, row)])
    if not update_columns:
        cursor.execute(
            f"""
            INSERT INTO master_contacts ({quoted_columns})
            SELECT {quoted_columns} FROM master_contacts_stage
            ON CONFLICT ("mobileNumber") DO NOTHING
            RETURNING TRUE AS inserted
            """
        )
        inserted = len(cursor.fetchall())
        return inserted, 0
    updates = ", ".join(
        f'"{column}" = COALESCE(EXCLUDED."{column}", master_contacts."{column}")'
        for column in update_columns
    )
    where_clause = " OR ".join(f'EXCLUDED."{column}" IS NOT NULL' for column in update_columns)
    cursor.execute(
        f"""
        INSERT INTO master_contacts ({quoted_columns})
        SELECT {quoted_columns} FROM master_contacts_stage
        ON CONFLICT ("mobileNumber") DO UPDATE SET {updates}
        WHERE {where_clause}
        RETURNING (xmax = 0) AS inserted
        """
    )
    flags = [row[0] for row in cursor.fetchall()]
    inserted = sum(1 for flag in flags if flag)
    updated = len(flags) - inserted
    return inserted, updated


def _bulk_insert_errors(cursor, job_id: int, errors: list[dict]) -> int:
    if not errors:
        return 0
    with cursor.copy(
        "COPY upload_job_errors (upload_job_id, row_number, reason, raw_data) FROM STDIN"
    ) as copy:
        for error in errors:
            copy.write_row(
                (job_id, error.get("row_number"), error["reason"], Jsonb(error.get("raw_data")))
            )
    return len(errors)


def bulk_write_batch(
    database_url: str,
    job_id: int,
    frame: pd.DataFrame,
    errors: list[dict],
    update_policy: dict | None = None,
) -> BulkWriteResult:
    """Atomically upsert contacts and append row errors with two COPY streams."""
    frame, duplicate_rows = _dedupe_batch(frame)
    update_columns = _update_columns_from_policy(update_policy)
    with psycopg.connect(normalize_database_url(database_url)) as connection, connection.cursor() as cursor:
        inserted, updated = _bulk_upsert_contacts(cursor, frame, update_columns)
        _bulk_insert_errors(cursor, job_id, errors)
        return BulkWriteResult(
            saved_rows=inserted + updated,
            inserted_rows=inserted,
            updated_rows=updated,
            duplicate_rows=duplicate_rows,
        )
