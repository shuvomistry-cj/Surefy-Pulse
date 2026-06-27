import csv
import zipfile
from datetime import date, datetime
from pathlib import Path
from uuid import uuid4
from xml.etree.ElementTree import ParseError

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename


ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
MAX_ROWS = 1_000_000


class SourceFileError(ValueError):
    pass


def _json_value(value):
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def validate_source_content(path: Path) -> None:
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        if not zipfile.is_zipfile(path):
            raise SourceFileError("The uploaded .xlsx file is not a valid Excel workbook.")
    elif suffix == ".csv":
        sample = path.read_bytes()[:8192]
        if b"\x00" in sample:
            raise SourceFileError("The uploaded CSV contains binary data.")
        try:
            sample.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise SourceFileError("CSV files must use UTF-8 encoding.") from exc
    else:
        raise SourceFileError("Only .xlsx and .csv files are accepted.")


def save_upload(file: FileStorage, upload_folder: Path) -> Path:
    original = secure_filename(file.filename or "")
    suffix = Path(original).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise SourceFileError("Only .xlsx and .csv files are accepted.")
    upload_folder.mkdir(parents=True, exist_ok=True)
    destination = upload_folder / f"{uuid4().hex}{suffix}"
    file.save(destination)
    try:
        validate_source_content(destination)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return destination


def inspect_source(path: Path, preview_limit: int = 25) -> tuple[list[str], list[dict], int]:
    try:
        if path.suffix.lower() == ".csv":
            return _inspect_csv(path, preview_limit)
        return _inspect_xlsx(path, preview_limit)
    except SourceFileError:
        raise
    except (csv.Error, UnicodeDecodeError, InvalidFileException, zipfile.BadZipFile, ParseError, OSError) as exc:
        raise SourceFileError("The source file could not be parsed.") from exc


def preview_source(path: Path, preview_limit: int = 25) -> tuple[list[str], list[dict]]:
    """Read only the header and requested rows; history previews must not rescan huge files."""
    validate_source_content(path)
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            raw_headers = list(reader.fieldnames or [])
            headers = [str(header).strip() for header in raw_headers]
            _validate_headers(headers)
            rows = []
            for index, row in enumerate(reader):
                if index >= preview_limit:
                    break
                rows.append({header: _json_value(row.get(raw)) for header, raw in zip(headers, raw_headers)})
            return headers, rows
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook.active.iter_rows(values_only=True)
        raw_headers = next(rows, ())
        headers = [_json_value(value).strip() for value in raw_headers]
        _validate_headers(headers)
        preview = []
        for values in rows:
            if not any(value is not None and str(value).strip() for value in values):
                continue
            padded = (*values, *([None] * max(0, len(headers) - len(values))))
            preview.append({header: _json_value(value) for header, value in zip(headers, padded)})
            if len(preview) >= preview_limit:
                break
        return headers, preview
    finally:
        workbook.close()


def _validate_headers(headers: list[str]) -> None:
    if not headers or any(not header for header in headers):
        raise SourceFileError("The source file must have a non-empty header row.")
    if len(headers) != len(set(headers)):
        raise SourceFileError("Source column headers must be unique.")


def _inspect_csv(path: Path, preview_limit: int) -> tuple[list[str], list[dict], int]:
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        raw_headers = list(reader.fieldnames or [])
        headers = [str(header).strip() for header in raw_headers]
        _validate_headers(headers)
        preview: list[dict] = []
        total_rows = 0
        for row in reader:
            total_rows += 1
            if total_rows <= preview_limit:
                preview.append({header: _json_value(row.get(raw_header)) for header, raw_header in zip(headers, raw_headers)})
            if total_rows > MAX_ROWS:
                raise SourceFileError("The file exceeds the 1,000,000-row upload limit.")
    if total_rows == 0:
        raise SourceFileError("The source file contains no data rows.")
    return headers, preview, total_rows


def _inspect_xlsx(path: Path, preview_limit: int) -> tuple[list[str], list[dict], int]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        rows = sheet.iter_rows(values_only=True)
        try:
            raw_headers = next(rows)
        except StopIteration as exc:
            raise SourceFileError("The workbook is empty.") from exc
        headers = [_json_value(value).strip() for value in raw_headers]
        _validate_headers(headers)
        preview: list[dict] = []
        total_rows = 0
        for values in rows:
            if not any(value is not None and str(value).strip() for value in values):
                continue
            total_rows += 1
            if total_rows <= preview_limit:
                padded = (*values, *([None] * max(0, len(headers) - len(values))))
                preview.append({header: _json_value(value) for header, value in zip(headers, padded)})
            if total_rows > MAX_ROWS:
                raise SourceFileError("The file exceeds the 1,000,000-row upload limit.")
    finally:
        workbook.close()
    if total_rows == 0:
        raise SourceFileError("The source file contains no data rows.")
    return headers, preview, total_rows
