from pathlib import Path

from app.extensions import db
from app.models import MasterContact, UploadJob, UploadJobError, UploadJobStatus


def test_history_lists_jobs_and_previews_first_25_rows(app, client):
    source = Path(app.config["UPLOAD_FOLDER"]) / "history.csv"
    source.parent.mkdir(parents=True)
    source.write_text("phone,name\n" + "\n".join(f"900000{i:04d},Person {i}" for i in range(30)), encoding="utf-8")
    with app.app_context():
        job = UploadJob(filename="raw.csv", stored_path=str(source), total_rows=30, status=UploadJobStatus.COMPLETED)
        db.session.add(job)
        db.session.commit()
        job_id = job.id
    page = client.get("/upload-history")
    assert page.status_code == 200 and b"raw.csv" in page.data
    preview = client.get(f"/api/upload-history/{job_id}/preview")
    assert preview.status_code == 200
    assert preview.json["preview_count"] == 25
    assert preview.json["total_rows"] == 30


def test_history_errors_and_delete_preserves_contacts(app, client):
    with app.app_context():
        contact = MasterContact(mobile_number="9876543210", tag="KEEP", full_address="Address")
        job = UploadJob(filename="bad.csv", status=UploadJobStatus.FAILED)
        db.session.add_all([contact, job])
        db.session.flush()
        db.session.add(UploadJobError(upload_job_id=job.id, row_number=7, reason="bad phone", raw_data={"phone": "x"}))
        db.session.commit()
        job_id = job.id
    errors = client.get(f"/api/upload-history/{job_id}/errors")
    assert errors.json["total_count"] == 1
    assert errors.json["rows"][0]["row_number"] == 7
    assert client.delete(f"/api/upload-history/{job_id}").status_code == 204
    with app.app_context():
        assert db.session.query(MasterContact).count() == 1
        assert db.session.get(UploadJob, job_id) is None


def test_filter_count_first_25_and_keyset_cursor(app, client):
    with app.app_context():
        db.session.add_all([
            MasterContact(mobile_number=f"900000{i:04d}", full_name=f"Alpha {i}", tag="TEAM_A" if i < 27 else "TEAM_B", full_address="Address")
            for i in range(35)
        ])
        db.session.commit()
    spec = {"filters": [{"field": "tag", "operator": "equals", "value": "TEAM_A"}], "page_size": 25}
    first = client.post("/api/filter-data/search", json=spec)
    assert first.status_code == 200
    assert first.json["total_count"] == 27
    assert len(first.json["rows"]) == 25
    spec["cursor"] = first.json["next_cursor"]
    second = client.post("/api/filter-data/search", json=spec)
    assert len(second.json["rows"]) == 2
    assert second.json["next_cursor"] is None


def test_filter_rejects_unknown_fields(client):
    response = client.post("/api/filter-data/search", json={"filters": [{"field": "drop table", "operator": "equals", "value": "x"}]})
    assert response.status_code == 400


def test_filter_page_shows_total_data(app, client):
    with app.app_context():
        db.session.add(MasterContact(mobile_number="9111111111", tag="TOTAL", full_address="Address"))
        db.session.commit()
    response = client.get("/filter-data")
    assert response.status_code == 200
    assert b"Total data" in response.data
    assert b"contacts" in response.data
