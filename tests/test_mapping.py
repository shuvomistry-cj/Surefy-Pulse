from app.mapping.schema import DERIVED_FIELD_NAMES, suggest_mapping, validate_mapping


def test_real_sample_headers_auto_map_to_section_5_fields():
    headers = [
        "Mobile Number", "Full Name", "Full Address", "Email Id", "DOB", "Tags", "Gender",
        "Occupation", "Company Name", "Designation", "Source File", "Source Folder",
    ]
    mapping = suggest_mapping(headers)
    assert mapping["mobileNumber"] == "Mobile Number"
    assert mapping["fullName"] == "Full Name"
    assert mapping["fullAddress"] == "Full Address"
    assert mapping["email"] == "Email Id"
    assert mapping["dateOfBirth"] == "DOB"
    assert mapping["gender"] == "Gender"
    assert mapping["currentCompany"] == "Company Name"
    assert mapping["currentDesignation"] == "Designation"
    assert "tag" not in mapping


def test_required_mapping_validation():
    headers = ["Mobile", "Address"]
    errors = validate_mapping(headers, {"mobileNumber": "Mobile"}, {"tag": ""})
    assert "fullAddress must be mapped" in errors
    assert "tag is required" in errors
    assert "postalCode" in DERIVED_FIELD_NAMES


def test_country_code_can_be_auto_selected_or_mapped():
    mapping = suggest_mapping(["Mobile", "Address", "Dial Code"])
    assert mapping["countryCode"] == "Dial Code"


def test_confident_header_typo_is_fuzzy_mapped():
    assert suggest_mapping(["Moblie Number"])["mobileNumber"] == "Moblie Number"
