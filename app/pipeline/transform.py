from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

import pandas as pd

from .cleaning import (
    clean_address,
    clean_text,
    extract_address_parts,
    normalize_date,
    normalize_gender,
    normalize_json_list,
    normalize_mobile,
    split_name,
    title_for_gender,
)
from .enrichment import enrich_address
from .gender import predict_genders


MASTER_COLUMNS = (
    "mobileNumber", "countryCode", "carrierName", "email", "fullName", "firstName", "middleName",
    "lastName", "gender", "title", "profilePicture", "dateOfBirth", "status", "profileType", "tag",
    "badges", "fullAddress", "street", "houseNo", "postalCode", "locality", "taluka", "district",
    "city", "state", "country", "addressType", "website", "facebook", "twitter", "currentSalary",
    "totalExperience", "currentCompany", "currentDesignation", "currentIndustry", "previousCompany",
    "previousDesignation",
)


@dataclass
class TransformResult:
    frame: pd.DataFrame
    errors: list[dict]
    processed_rows: int
    dropped_rows: int


def _mapped_series(raw: pd.DataFrame, mapping: dict, field: str):
    source = mapping.get(field)
    return raw[source] if source in raw.columns else pd.Series([None] * len(raw), index=raw.index)


def _json_safe(value):
    if value is None or value is pd.NA:
        return None
    try:
        if not isinstance(value, (str, list, dict, tuple)) and pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (date, datetime, Decimal)):
        return str(value)
    return str(value)


def _infer_genders_for_positions(name_parts, positions: list[int], predictor) -> list[str]:
    names = [name_parts[position][1] or name_parts[position][0] or "" for position in positions]
    inferred = predictor(names) if names else []
    return [normalize_gender(gender) for gender in inferred]


def transform_chunk(
    raw: pd.DataFrame,
    mapping: dict,
    derived_fields: list[str],
    options: dict,
    pincode_index: dict[str, list[dict]],
    source_row_start: int = 2,
    gender_predictor=None,
) -> TransformResult:
    raw = raw.copy()
    raw.columns = [str(column) for column in raw.columns]
    output = pd.DataFrame(index=raw.index)
    processed_rows = len(raw)

    for field in (
        "carrierName", "email", "profilePicture", "website", "facebook", "twitter", "currentCompany",
        "currentDesignation", "currentIndustry",
    ):
        output[field] = _mapped_series(raw, mapping, field).map(clean_text)
    output["mobileNumber"] = _mapped_series(raw, mapping, "mobileNumber").map(normalize_mobile)
    output["fullAddress"] = _mapped_series(raw, mapping, "fullAddress").map(clean_address)

    name_parts = _mapped_series(raw, mapping, "fullName").map(split_name)
    output["fullName"] = name_parts.map(lambda value: value[0])
    output["firstName"] = name_parts.map(lambda value: value[1] if "firstName" in derived_fields else None)
    output["middleName"] = name_parts.map(lambda value: value[2] if "middleName" in derived_fields else None)
    output["lastName"] = name_parts.map(lambda value: value[3] if "lastName" in derived_fields else None)

    predictor = gender_predictor or predict_genders
    name_part_list = name_parts.tolist()
    if mapping.get("gender"):
        genders = _mapped_series(raw, mapping, "gender").map(normalize_gender).tolist()
        fallback_positions = [
            position for position, gender in enumerate(genders)
            if gender == "UNKNOWN" and (name_part_list[position][1] or name_part_list[position][0])
        ]
        for position, gender in zip(
            fallback_positions,
            _infer_genders_for_positions(name_part_list, fallback_positions, predictor),
        ):
            if gender != "UNKNOWN":
                genders[position] = gender
        output["gender"] = genders
    elif "gender" in derived_fields:
        nonempty_positions = [
            position for position, parts in enumerate(name_part_list)
            if parts[1] or parts[0]
        ]
        genders = ["UNKNOWN"] * len(name_part_list)
        for position, gender in zip(
            nonempty_positions,
            _infer_genders_for_positions(name_part_list, nonempty_positions, predictor),
        ):
            genders[position] = gender
        output["gender"] = genders
    else:
        output["gender"] = "UNKNOWN"
    output["title"] = output["gender"].map(title_for_gender) if "title" in derived_fields else None

    address_parts = output["fullAddress"].map(extract_address_parts)
    output["street"] = address_parts.map(lambda value: value[0] if "street" in derived_fields else None)
    output["houseNo"] = address_parts.map(lambda value: value[1] if "houseNo" in derived_fields else None)
    output["postalCode"] = address_parts.map(lambda value: value[2] if "postalCode" in derived_fields else None)
    enrichments = [enrich_address(address, pincode, pincode_index) for address, pincode in zip(output["fullAddress"], output["postalCode"])]
    for field in ("locality", "taluka", "district", "city", "state"):
        output[field] = [
            ((clean_text(item[field]) or "")[:100] or None) if field in derived_fields else None
            for item in enrichments
        ]

    auto_country = bool(options.get("auto_country_code", True))
    if mapping.get("countryCode") and not auto_country:
        output["countryCode"] = _mapped_series(raw, mapping, "countryCode").map(
            lambda value: (clean_text(value) or "")[:4] or None
        )
    else:
        output["countryCode"] = str(options.get("country_code") or "+91")[:4]
    output["dateOfBirth"] = _mapped_series(raw, mapping, "dateOfBirth").map(normalize_date)
    output["status"] = options.get("status", "UNVERIFIED")
    output["profileType"] = options.get("profile_type", "PERSONAL")
    output["tag"] = str(options.get("tag", "")).strip()[:100]
    output["badges"] = clean_text(options.get("badges"))
    output["country"] = "India"
    output["addressType"] = options.get("address_type", "HOME")
    salary = pd.to_numeric(_mapped_series(raw, mapping, "currentSalary"), errors="coerce")
    output["currentSalary"] = salary.where(salary.abs() <= 9_999_999_999.99)
    experience = pd.to_numeric(
        _mapped_series(raw, mapping, "totalExperience"), errors="coerce"
    )
    output["totalExperience"] = experience.map(
        lambda value: int(round(value)) if pd.notna(value) and abs(value) <= 2_147_483_647 else None
    )
    output["previousCompany"] = _mapped_series(raw, mapping, "previousCompany").map(normalize_json_list)
    output["previousDesignation"] = _mapped_series(raw, mapping, "previousDesignation").map(normalize_json_list)

    errors = []
    invalid_mobile = output["mobileNumber"].isna()
    invalid_address = output["fullAddress"].isna()
    invalid_country_code = output["countryCode"].isna()
    for position, (index, row) in enumerate(raw.iterrows()):
        if not (invalid_mobile.loc[index] or invalid_address.loc[index] or invalid_country_code.loc[index]):
            continue
        reasons = []
        if invalid_mobile.loc[index]: reasons.append("missing mobile number")
        if invalid_address.loc[index]: reasons.append("missing full address")
        if invalid_country_code.loc[index]: reasons.append("missing country code")
        errors.append({
            "row_number": source_row_start + position,
            "reason": "; ".join(reasons),
            "raw_data": {str(key): _json_safe(value) for key, value in row.items()},
        })
    invalid = invalid_mobile | invalid_address | invalid_country_code
    output = output[~invalid]
    output = output.reindex(columns=MASTER_COLUMNS)
    output = output.astype(object).where(pd.notna(output), None)
    return TransformResult(output, errors, processed_rows, int(invalid.sum()))
