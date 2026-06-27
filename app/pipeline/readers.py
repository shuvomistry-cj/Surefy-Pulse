from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from .cleaning import normalize_mobile


def split_ranges(total_rows: int, worker_count: int) -> list[tuple[int, int]]:
    if total_rows <= 0:
        return []
    workers = min(max(1, worker_count), total_rows)
    base, remainder = divmod(total_rows, workers)
    ranges = []
    start = 0
    for worker in range(workers):
        size = base + (1 if worker < remainder else 0)
        ranges.append((start, start + size))
        start += size
    return ranges


def iter_file_batches(path: Path, start: int, end: int, batch_size: int):
    if path.suffix.lower() == ".csv":
        yield from _iter_csv(path, start, end, batch_size)
    else:
        yield from _iter_xlsx(path, start, end, batch_size)


def count_duplicate_mobiles(path: Path, total_rows: int, mobile_column: str, batch_size: int) -> int:
    seen: set[str] = set()
    duplicate_rows = 0
    if not mobile_column:
        return 0
    for _batch_start, frame in iter_file_batches(path, 0, total_rows, batch_size):
        if mobile_column not in frame.columns:
            continue
        for mobile in frame[mobile_column].map(normalize_mobile):
            if not mobile:
                continue
            if mobile in seen:
                duplicate_rows += 1
            else:
                seen.add(mobile)
    return duplicate_rows


def _iter_csv(path: Path, start: int, end: int, batch_size: int):
    remaining = end - start
    reader = pd.read_csv(
        path,
        dtype=object,
        encoding="utf-8-sig",
        skiprows=range(1, start + 1),
        nrows=remaining,
        chunksize=batch_size,
        keep_default_na=False,
    )
    cursor = start
    for frame in reader:
        frame.columns = [str(column).strip() for column in frame.columns]
        yield cursor, frame
        cursor += len(frame)


def _iter_xlsx(path: Path, start: int, end: int, batch_size: int):
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        headers = [str(value).strip() for value in next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))]
        batch = []
        batch_start = start
        for values in sheet.iter_rows(min_row=start + 2, max_row=end + 1, values_only=True):
            batch.append(values)
            if len(batch) >= batch_size:
                yield batch_start, pd.DataFrame(batch, columns=headers)
                batch_start += len(batch)
                batch = []
        if batch:
            yield batch_start, pd.DataFrame(batch, columns=headers)
    finally:
        workbook.close()
