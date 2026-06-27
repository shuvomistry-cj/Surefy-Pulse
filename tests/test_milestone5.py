import pandas as pd

from app.dashboard.stats import get_dashboard_stats
from app.extensions import db
from app.models import AppSetting, Gender, MasterContact, ProfileType, Tag, VerificationStatus
from app.pipeline.bulk import _dedupe_batch, _update_columns_from_policy


def test_dashboard_stats_are_cached_and_grouped(client, app):
    with app.app_context():
        db.session.add_all([
            MasterContact(
                mobile_number="9000000001", tag="A", full_address="Address",
                district="Chittoor", state="Andhra Pradesh", gender=Gender.MALE,
                status=VerificationStatus.VERIFIED, profile_type=ProfileType.PERSONAL,
            ),
            MasterContact(
                mobile_number="9000000002", tag="A", full_address="Address",
                district="Chittoor", state="Andhra Pradesh", gender=Gender.FEMALE,
                status=VerificationStatus.UNVERIFIED, profile_type=ProfileType.BUSINESS,
            ),
        ])
        db.session.commit()

    response = client.get("/api/dashboard/stats?refresh=1")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["total_contacts"] == 2
    assert payload["top_districts"][0] == {"label": "Chittoor", "count": 2}
    assert payload["top_states"][0] == {"label": "Andhra Pradesh", "count": 2}

    with app.app_context():
        assert db.session.get(AppSetting, "dashboard_stats_cache") is not None
        assert get_dashboard_stats(fast=True)["cached"] is True


def test_settings_defaults_and_tag_management(client, app):
    response = client.put("/api/settings/defaults", json={"default_worker_count": 12, "default_country_code": "+91"})
    assert response.status_code == 200
    assert response.get_json()["default_worker_count"] == 12

    created = client.post("/api/settings/tags", json={"name": "ApEPDCL"})
    assert created.status_code == 201
    tag_id = created.get_json()["id"]
    duplicate = client.post("/api/settings/tags", json={"name": "apepdcl"})
    assert duplicate.status_code == 201
    assert duplicate.get_json()["id"] == tag_id
    assert client.delete(f"/api/settings/tags/{tag_id}").status_code == 204
    with app.app_context():
        assert db.session.query(Tag).count() == 0


def test_bulk_batch_dedupes_duplicate_mobile_numbers_before_upsert():
    frame = pd.DataFrame([
        {"mobileNumber": "9999999999", "fullName": "Old", "email": None, "currentCompany": "Acme"},
        {"mobileNumber": "8888888888", "fullName": "Only", "email": None, "currentCompany": None},
        {"mobileNumber": "9999999999", "fullName": "New", "email": "new@example.com", "currentCompany": None},
    ])
    deduped, duplicate_count = _dedupe_batch(frame)
    merged = deduped[deduped["mobileNumber"] == "9999999999"].iloc[0]
    assert duplicate_count == 1
    assert list(deduped["mobileNumber"]) == ["9999999999", "8888888888"]
    assert merged["email"] == "new@example.com"
    assert merged["currentCompany"] == "Acme"


def test_update_policy_allows_only_selected_existing_columns_to_update():
    columns = _update_columns_from_policy({
        "email": "UPDATE",
        "dateOfBirth": "IGNORE",
        "mobileNumber": "UPDATE",
        "unknown": "UPDATE",
    })
    assert columns == ("email",)
