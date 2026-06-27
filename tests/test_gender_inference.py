import pandas as pd

from app.pipeline import gender
from app.pipeline.transform import transform_chunk


def test_gender_predictor_falls_back_from_naampy_unknown_to_gender_guesser(monkeypatch):
    monkeypatch.setattr(gender, "_predict_with_naampy", lambda names: ["UNKNOWN", "FEMALE"])
    monkeypatch.setattr(gender, "_predict_with_gender_guesser", lambda names: ["MALE"])

    assert gender.predict_genders(["Rahul", "Priya"]) == ["MALE", "FEMALE"]


def test_gender_predictor_uses_gender_guesser_when_naampy_is_unavailable(monkeypatch):
    def fail(_names):
        raise gender.GenderInferenceError("missing")

    monkeypatch.setattr(gender, "_predict_with_naampy", fail)
    monkeypatch.setattr(gender, "_predict_with_gender_guesser", lambda names: ["mostly_female"])

    assert gender.predict_genders(["Priya"]) == ["FEMALE"]


def test_mapped_unknown_gender_falls_back_to_name_prediction():
    raw = pd.DataFrame([{
        "Mobile": "9876543210",
        "Name": "Rahul Sharma",
        "Address": "Main Street!500001",
        "Gender": "",
    }])

    result = transform_chunk(
        raw,
        {"mobileNumber": "Mobile", "fullName": "Name", "fullAddress": "Address", "gender": "Gender"},
        ["firstName", "gender", "title", "postalCode"],
        {"tag": "GENDER_TEST"},
        {},
        gender_predictor=lambda names: ["MALE"],
    )

    row = result.frame.iloc[0]
    assert row["gender"] == "MALE"
    assert row["title"] == "MR"
