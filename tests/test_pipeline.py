import pandas as pd

from app.pipeline.cleaning import clean_address, extract_address_parts, normalize_json_list, split_name
from pathlib import Path

from app.pipeline.readers import iter_file_batches, split_ranges
from app.pipeline.transform import transform_chunk


DERIVED = [
    "firstName", "middleName", "lastName", "gender", "title", "street", "houseNo", "postalCode",
    "locality", "taluka", "district", "city", "state",
]


def test_real_address_pattern_is_cleaned_parsed_and_enriched():
    raw = pd.DataFrame([{
        "Mobile Number": "9490186868",
        "Full Name": "Mr. Cristofer Lolan John",
        "Full Address": "2-42-6/24,!R.C.M. School Street,Alcot Gardens!rajamandry arban,!East Godavari!Andhra Pradesh!533101",
        "Gender": "M",
        "DOB": "13/05/1962",
    }])
    mapping = {
        "mobileNumber": "Mobile Number", "fullName": "Full Name", "fullAddress": "Full Address",
        "gender": "Gender", "dateOfBirth": "DOB",
    }
    pincode_index = {"533101": [
        {"locality": "Other", "taluka": "Rajahmundry", "district": "East Godavari", "state": "Andhra Pradesh"},
        {"locality": "Alcot Gardens", "taluka": "Different", "district": "Different", "state": "Different"},
    ]}
    result = transform_chunk(raw, mapping, DERIVED, {"tag": "RAW"}, pincode_index)
    row = result.frame.iloc[0]
    assert row["fullAddress"] == "2-42-6/24,R.C.M. School Street,Alcot Gardens,rajamandry arban,East Godavari,Andhra Pradesh,533101"
    assert row["street"] == "2-42-6/24,R.C.M. School Street"
    assert row["houseNo"] == "2-42-6/24"
    assert row["postalCode"] == "533101"
    assert (row["firstName"], row["middleName"], row["lastName"]) == ("Cristofer", "Lolan", "John")
    assert (row["gender"], row["title"]) == ("MALE", "MR")
    assert row["locality"] == "Alcot Gardens"
    assert row["taluka"] == "Rajahmundry"
    assert row["city"] == row["district"] == "East Godavari"


def test_missing_mobile_is_dropped_and_gender_predictor_is_injectable():
    raw = pd.DataFrame([
        {"Mobile": "", "Name": "Asha Rao", "Address": "Road!500001"},
        {"Mobile": "123", "Name": "Asha Rao", "Address": "Road!500001"},
    ])
    result = transform_chunk(
        raw,
        {"mobileNumber": "Mobile", "fullName": "Name", "fullAddress": "Address"},
        DERIVED,
        {"tag": "T"},
        {},
        source_row_start=20,
        gender_predictor=lambda names: ["FEMALE" for _ in names],
    )
    assert result.processed_rows == 2
    assert result.dropped_rows == 1
    assert result.errors[0]["row_number"] == 20
    assert result.frame.iloc[0]["gender"] == "FEMALE"
    assert result.frame.iloc[0]["title"] == "MRS"


def test_gender_fallback_uses_name_even_if_first_name_output_is_disabled():
    result = transform_chunk(
        pd.DataFrame([{"Mobile": "123", "Name": "Asha Rao", "Address": "Road!500001"}]),
        {"mobileNumber": "Mobile", "fullName": "Name", "fullAddress": "Address"},
        ["gender", "title", "postalCode"],
        {"tag": "T"},
        {},
        gender_predictor=lambda names: ["FEMALE"],
    )
    assert result.frame.iloc[0]["firstName"] is None
    assert result.frame.iloc[0]["gender"] == "FEMALE"


def test_name_and_address_edge_cases():
    assert split_name("  Ms.  Asha  ")[1:] == ("Asha", None, None)
    assert split_name("Asha Rao")[1:] == ("Asha", None, "Rao")
    assert clean_address("13-114/5,!,!Poranki!.!521137") == "13-114/5,Poranki,521137"
    assert extract_address_parts("No house,Road,500001")[1] is None
    assert normalize_json_list("Acme;Globex|Initech") == ["Acme", "Globex", "Initech"]


def test_work_is_split_into_at_most_configured_workers():
    assert split_ranges(10, 3) == [(0, 4), (4, 7), (7, 10)]
    assert split_ranges(2, 30) == [(0, 1), (1, 2)]


def test_first_real_workbook_batch_transforms_without_drops():
    batch_start, raw = next(iter_file_batches(Path("Sample Raw Data.xlsx"), 0, 25, 25))
    result = transform_chunk(
        raw,
        {
            "mobileNumber": "Mobile Number", "fullName": "Full Name", "fullAddress": "Full Address",
            "email": "Email Id", "dateOfBirth": "DOB", "gender": "Gender",
            "currentCompany": "Company Name", "currentDesignation": "Designation",
        },
        DERIVED,
        {"tag": "RAW", "auto_country_code": True, "country_code": "+91"},
        {},
        source_row_start=batch_start + 2,
    )
    assert result.processed_rows == 25
    assert result.dropped_rows == 0
    assert len(result.frame) == 25
    assert result.frame["postalCode"].str.fullmatch(r"\d{6}").all()
