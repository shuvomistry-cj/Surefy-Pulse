import re
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher


@dataclass(frozen=True)
class TargetField:
    name: str
    label: str
    mode: str
    required: bool = False
    aliases: tuple[str, ...] = ()


TARGET_FIELDS = (
    TargetField("mobileNumber", "Mobile Number", "AUTO", True, ("mobile", "mobile no", "mob no", "phone", "phone number")),
    TargetField("countryCode", "Country Code", "AUTO", True, ("country code", "dial code")),
    TargetField("carrierName", "Carrier Name", "AUTO", aliases=("operator", "mobile operator", "carrier")),
    TargetField("email", "Email", "AUTO", aliases=("email id", "email address")),
    TargetField("fullName", "Full Name", "AUTO", aliases=("name", "customer name")),
    TargetField("firstName", "First Name", "DERIVED"),
    TargetField("middleName", "Middle Name", "DERIVED"),
    TargetField("lastName", "Last Name", "DERIVED"),
    TargetField("gender", "Gender", "DERIVED", aliases=("sex",)),
    TargetField("title", "Title", "DERIVED"),
    TargetField("profilePicture", "Profile Picture", "AUTO", aliases=("photo", "avatar", "image")),
    TargetField("dateOfBirth", "Date of Birth", "AUTO", aliases=("dob", "birth date", "birthdate")),
    TargetField("status", "Verification Status", "MANUAL"),
    TargetField("profileType", "Profile Type", "MANUAL"),
    TargetField("tag", "Tag", "MANUAL", True),
    TargetField("badges", "Badges", "MANUAL"),
    TargetField("fullAddress", "Full Address", "AUTO", True, ("address", "postal address")),
    TargetField("street", "Street", "DERIVED"),
    TargetField("houseNo", "House Number", "DERIVED"),
    TargetField("postalCode", "Postal Code", "DERIVED"),
    TargetField("locality", "Locality", "DERIVED"),
    TargetField("taluka", "Taluka", "DERIVED"),
    TargetField("district", "District", "DERIVED"),
    TargetField("city", "City", "DERIVED"),
    TargetField("state", "State", "DERIVED"),
    TargetField("country", "Country", "DEFAULT"),
    TargetField("addressType", "Address Type", "MANUAL"),
    TargetField("website", "Website", "AUTO", aliases=("url",)),
    TargetField("facebook", "Facebook", "AUTO", aliases=("facebook url", "fb")),
    TargetField("twitter", "Twitter", "AUTO", aliases=("twitter url", "x")),
    TargetField("currentSalary", "Current Salary", "AUTO", aliases=("salary",)),
    TargetField("totalExperience", "Total Experience", "AUTO", aliases=("experience", "years experience")),
    TargetField("currentCompany", "Current Company", "AUTO", aliases=("company", "company name", "employer")),
    TargetField("currentDesignation", "Current Designation", "AUTO", aliases=("designation", "job title")),
    TargetField("currentIndustry", "Current Industry", "AUTO", aliases=("industry", "sector")),
    TargetField("previousCompany", "Previous Company", "AUTO", aliases=("previous companies", "past company")),
    TargetField("previousDesignation", "Previous Designation", "AUTO", aliases=("previous designations", "past designation")),
)

FIELD_BY_NAME = {field.name: field for field in TARGET_FIELDS}
DERIVED_FIELD_NAMES = tuple(field.name for field in TARGET_FIELDS if field.mode == "DERIVED")
MAPPABLE_FIELD_NAMES = tuple(field.name for field in TARGET_FIELDS if field.mode in {"AUTO", "DERIVED"})
UPDATE_POLICY_FIELD_NAMES = tuple(
    field.name
    for field in TARGET_FIELDS
    if field.name not in {"mobileNumber"} and field.mode in {"AUTO", "DERIVED", "MANUAL", "DEFAULT"}
)


def normalize_header(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).casefold())


def suggest_mapping(headers: list[str]) -> dict[str, str]:
    normalized_headers = {normalize_header(header): header for header in headers}
    suggestions: dict[str, str] = {}
    for field in TARGET_FIELDS:
        if field.mode not in {"AUTO", "DERIVED"}:
            continue
        candidates = (field.name, field.label, *field.aliases)
        for candidate in candidates:
            match = normalized_headers.get(normalize_header(candidate))
            if match is not None:
                suggestions[field.name] = match
                break
        if field.name in suggestions:
            continue
        best_header = None
        best_score = 0.0
        for header in headers:
            normalized_header = normalize_header(header)
            for candidate in candidates:
                score = SequenceMatcher(None, normalized_header, normalize_header(candidate)).ratio()
                if score > best_score:
                    best_header, best_score = header, score
        if best_header is not None and best_score >= 0.88:
            suggestions[field.name] = best_header
    return suggestions


def schema_payload() -> list[dict]:
    return [asdict(field) for field in TARGET_FIELDS]


def validate_mapping(headers: list[str], mapping: dict, options: dict) -> list[str]:
    errors: list[str] = []
    header_set = set(headers)
    unknown_fields = set(mapping) - set(FIELD_BY_NAME)
    if unknown_fields:
        errors.append(f"Unknown target fields: {', '.join(sorted(unknown_fields))}")
    for target, source in mapping.items():
        if source and source not in header_set:
            errors.append(f"{target} references missing source column {source!r}")
    for required in ("mobileNumber", "fullAddress"):
        if not mapping.get(required):
            errors.append(f"{required} must be mapped")
    if not str(options.get("tag", "")).strip():
        errors.append("tag is required")
    if not options.get("auto_country_code", True) and not mapping.get("countryCode"):
        if not str(options.get("country_code", "")).strip():
            errors.append("countryCode must be mapped or entered")
    return errors
