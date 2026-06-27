from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import UploadJob


def test_upload_preview_and_mapping_persist(client, app, monkeypatch):
    with Path("Sample Raw Data.xlsx").open("rb") as source:
        response = client.post("/uploads", data={"file": (source, "sample.xlsx")})
    assert response.status_code == 201
    payload = response.get_json()
    assert payload["total_rows"] == 499
    assert len(payload["preview"]) == 25
    assert payload["tags"] == []

    mapping = payload["suggested_mapping"]
    response = client.put(
        f"/mapping/jobs/{payload['job_id']}",
        json={
            "mapping": mapping,
            "derived_fields": DERIVED,
            "options": {
                "tag": "RAW", "status": "UNVERIFIED", "profile_type": "PERSONAL",
                "address_type": "HOME", "worker_count": 10, "auto_country_code": True,
                "country_code": "+91",
            },
        },
    )
    assert response.status_code == 200
    with app.app_context():
        job = db.session.get(UploadJob, payload["job_id"])
        assert job.column_mapping["mobileNumber"] == "Mobile Number"
        assert job.job_options["tag"] == "RAW"
        assert job.worker_count == 10

    monkeypatch.setattr("app.processing.tasks.enqueue_upload_job", lambda job_id: "task-123")
    response = client.post(f"/api/jobs/{payload['job_id']}/start")
    assert response.status_code == 202
    assert response.get_json()["task_id"] == "task-123"
    response = client.get(f"/api/jobs/{payload['job_id']}/progress")
    assert response.status_code == 200
    assert response.get_json()["total_rows"] == 499
    response = client.post(f"/api/jobs/{payload['job_id']}/cancel")
    assert response.status_code == 200
    assert response.get_json()["cancel_requested"] is True


DERIVED = [
    "firstName", "middleName", "lastName", "title", "street", "houseNo", "postalCode",
    "locality", "taluka", "district", "city", "state",
]


def test_upload_returns_actionable_json_when_database_commit_fails(client, app, monkeypatch):
    def fail_commit():
        raise SQLAlchemyError("database unavailable")

    monkeypatch.setattr(db.session, "commit", fail_commit)
    with Path("Sample Raw Data.xlsx").open("rb") as source:
        response = client.post("/uploads", data={"file": (source, "sample.xlsx")})
    assert response.status_code == 503
    assert "flask --app run.py doctor" in response.get_json()["error"]
    assert list(app.config["UPLOAD_FOLDER"].glob("*")) == []
