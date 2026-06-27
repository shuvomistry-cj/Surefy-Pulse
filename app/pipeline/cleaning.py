import json
import re
from datetime import date

import pandas as pd


HOUSE_NUMBER_PATTERN = re.compile(r"^[0-9][0-9A-Za-z\-/]*$")
POSTAL_CODE_PATTERN = re.compile(r"\b\d{6}\b")
STREET_WORD_PATTERN = re.compile(
    r"\b(street|road|rd|lane|nagar|colony|gardens?|avenue|marg|highway|cross|layout)\b",
    re.IGNORECASE,
)
TITLE_PATTERN = re.compile(r"^(mr|mrs|ms|miss|dr|shri|smt)\.?\s+", re.IGNORECASE)


def clean_text(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text or None


def normalize_mobile(value) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    if re.fullmatch(r"\d+\.0", text):
        text = text[:-2]
    return re.sub(r"\s+", "", text)[:50] or None


def clean_address(value) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    segments = []
    for segment in text.replace("!", ",").split(","):
        segment = re.sub(r"\s+", " ", segment).strip()
        if not segment or not re.search(r"[A-Za-z0-9]", segment):
            continue
        segments.append(segment)
    return ",".join(segments)[:255] or None


def extract_address_parts(address: str | None) -> tuple[str | None, str | None, str | None]:
    if not address:
        return None, None, None
    segments = [segment.strip() for segment in address.split(",") if segment.strip()]
    first = segments[0] if segments else ""
    first_token = first.split()[0] if first else ""
    house_no = first_token if HOUSE_NUMBER_PATTERN.fullmatch(first_token) else None
    street = None
    if house_no:
        street_parts = [first]
        if len(segments) > 1 and STREET_WORD_PATTERN.search(segments[1]):
            street_parts.append(segments[1])
        street = ",".join(street_parts)[:255]
    postal_match = POSTAL_CODE_PATTERN.search(address)
    return street, house_no[:100] if house_no else None, postal_match.group(0) if postal_match else None


def split_name(value) -> tuple[str | None, str | None, str | None, str | None]:
    full_name = clean_text(value)
    if not full_name:
        return None, None, None, None
    without_title = TITLE_PATTERN.sub("", full_name).strip()
    tokens = without_title.split()
    if not tokens:
        return full_name, None, None, None
    if len(tokens) == 1:
        return full_name, tokens[0], None, None
    if len(tokens) == 2:
        return full_name, tokens[0], None, tokens[1]
    return full_name, tokens[0], " ".join(tokens[1:-1]), tokens[-1]


def normalize_gender(value) -> str:
    text = (clean_text(value) or "").casefold().replace("_", " ")
    if text in {"m", "male", "man", "boy"}:
        return "MALE"
    if text in {"f", "female", "woman", "girl"}:
        return "FEMALE"
    if text in {"o", "other", "nonbinary", "non binary", "third gender", "transgender"}:
        return "OTHER"
    return "UNKNOWN"


def title_for_gender(gender: str) -> str | None:
    return {"MALE": "MR", "FEMALE": "MRS", "OTHER": "MX"}.get(gender)


def normalize_date(value) -> date | None:
    if value is None or pd.isna(value):
        return None
    converted = pd.to_datetime(value, errors="coerce", format="mixed", dayfirst=True)
    return None if pd.isna(converted) else converted.date()


def normalize_json_list(value) -> list | None:
    text = clean_text(value)
    if not text:
        return None
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()] or None
        except json.JSONDecodeError:
            pass
    values = [part.strip() for part in re.split(r"[;,|]", text) if part.strip()]
    return values or None
