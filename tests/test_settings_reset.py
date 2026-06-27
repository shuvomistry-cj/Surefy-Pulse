from pathlib import Path

from app.extensions import db
from app.models import ExportJob, MasterContact, PincodeLookup, Tag, UploadJob, UploadJobError, UploadJobStatus


def test_reset_requires_exact_confirmation(app, client):
    response = client.post("/api/settings/reset-database", json={"confirmation": "reset"})
    assert response.status_code == 400


def test_reset_deletes_user_data_files_and_preserves_lookup(app, client):
    upload = Path(app.config["UPLOAD_FOLDER"]) / "source.csv"
    export = Path(app.config["EXPORT_FOLDER"]) / "result.csv"
    upload.parent.mkdir(parents=True, exist_ok=True)
    export.parent.mkdir(parents=True, exist_ok=True)
    upload.write_text("source", encoding="utf-8")
    export.write_text("export", encoding="utf-8")
    with app.app_context():
        contact = MasterContact(mobile_number="9876543210", tag="RESET", full_address="Address")
        job = UploadJob(filename="source.csv", stored_path=str(upload), status=UploadJobStatus.COMPLETED)
        db.session.add_all([contact, job, Tag(name="RESET"), PincodeLookup(pincode="500001", locality="Test"), ExportJob(filter_spec={}, file_path=str(export))])
        db.session.flush()
        db.session.add(UploadJobError(upload_job_id=job.id, reason="example"))
        db.session.commit()

    response = client.post("/api/settings/reset-database", json={"confirmation": "RESET DATABASE"})
    assert response.status_code == 200
    assert response.json["deleted"]["contacts"] == 1
    assert not upload.exists() and not export.exists()
    with app.app_context():
        assert db.session.query(MasterContact).count() == 0
        assert db.session.query(UploadJob).count() == 0
        assert db.session.query(UploadJobError).count() == 0
        assert db.session.query(Tag).count() == 0
        assert db.session.query(ExportJob).count() == 0
        assert db.session.query(PincodeLookup).count() == 1
