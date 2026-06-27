from pathlib import Path

from app.upload.services import inspect_source


def test_real_xlsx_preview_is_limited_and_counts_all_rows():
    headers, preview, total = inspect_source(Path("Sample Raw Data.xlsx"))
    assert total == 499
    assert len(preview) == 25
    assert headers[:5] == ["Mobile Number", "Full Name", "Full Address", "Email Id", "DOB"]
    assert "!" in preview[0]["Full Address"]


def test_csv_inspection_preserves_strings(tmp_path):
    source = tmp_path / "source.csv"
    source.write_text("Mobile,Address\n00123,House Road!Town\n", encoding="utf-8")
    headers, preview, total = inspect_source(source)
    assert headers == ["Mobile", "Address"]
    assert preview == [{"Mobile": "00123", "Address": "House Road!Town"}]
    assert total == 1
