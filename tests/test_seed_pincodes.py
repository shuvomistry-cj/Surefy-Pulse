from pathlib import Path

import pytest

from scripts.seed_pincodes import ACTUAL_HEADERS, normalize_database_url, validate_headers


def test_real_pincode_headers_are_supported():
    assert validate_headers(Path("pincode.csv")) == ACTUAL_HEADERS


def test_unexpected_headers_fail_fast(tmp_path):
    source = tmp_path / "wrong.csv"
    source.write_text("pincode,locality,taluk,district,state\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unexpected pincode headers"):
        validate_headers(source)


def test_sqlalchemy_psycopg_url_is_normalized():
    assert normalize_database_url("postgresql+psycopg://u:p@db/name") == "postgresql://u:p@db/name"
