from app.extensions import db
from app.models import MasterContact, VerificationApiError, VerificationStatus
from app.verification import service
from app.verification.service import call_verification_api, dashboard_payload, process_one


def test_verification_dashboard_route(client, app):
    with app.app_context():
        db.session.add(MasterContact(mobile_number="9692596925", full_name="Sankar", tag="V", full_address="Address"))
        db.session.commit()

    response = client.get("/verification-module")
    assert response.status_code == 200
    assert b"Verification Module" in response.data

    payload = client.get("/verification/dashboard").get_json()
    assert payload["rows_with_mobile_count"] == 1
    assert "total_records_count" not in payload
    assert payload["status_counts"]["UNVERIFIED"] == 1


def test_process_one_updates_name_and_marks_semi_verified(app):
    with app.app_context():
        contact = MasterContact(mobile_number="9692596925", full_name="Sankar", tag="V", full_address="Address")
        db.session.add(contact)
        db.session.commit()

        checked, updated = process_one(contact, api_client=lambda mobile: "VYSYARAJU SANKAR RAO")

        assert checked is True
        assert updated is True
        assert contact.full_name == "VYSYARAJU SANKAR RAO"
        assert contact.status == VerificationStatus.SEMI_VERIFIED
        assert contact.checked_verification is True
        assert contact.verification_checked_at is not None
        assert contact.verified_name_updated_at is not None
        stats = dashboard_payload()
        assert stats["total_number_checked"] == 1
        assert stats["total_rows_updated"] == 1
        assert stats["cron_run_count"] == 1
        assert stats["name_updated_count"] == 1


def test_process_one_without_name_marks_checked_but_stays_unverified(app):
    with app.app_context():
        contact = MasterContact(mobile_number="9000000001", full_name="Unknown", tag="V", full_address="Address")
        db.session.add(contact)
        db.session.commit()

        checked, updated = process_one(contact, api_client=lambda mobile: None)

        assert checked is True
        assert updated is False
        assert contact.full_name == "Unknown"
        assert contact.status == VerificationStatus.UNVERIFIED
        assert contact.checked_verification is True
        assert dashboard_payload()["total_number_checked"] == 1


def test_api_failure_logs_error_and_keeps_record_retryable(app):
    with app.app_context():
        contact = MasterContact(mobile_number="9000000002", full_name="Retry", tag="V", full_address="Address")
        db.session.add(contact)
        db.session.commit()

        def fail(_mobile):
            raise TimeoutError("slow api")

        checked, updated = process_one(contact, api_client=fail)

        assert checked is False
        assert updated is False
        assert contact.checked_verification is False
        assert contact.status == VerificationStatus.UNVERIFIED
        assert db.session.query(VerificationApiError).count() == 1
        stats = dashboard_payload()
        assert stats["total_number_checked"] == 0
        assert stats["api_error_count"] == 1


def test_start_stop_endpoints(client):
    assert client.post("/verification/start").status_code == 200
    assert client.get("/verification/status").status_code == 200
    assert client.post("/verification/stop").status_code == 200


def test_verification_api_config_is_saved_and_sent(client, app, monkeypatch):
    response = client.post("/verification/config", json={"header_key": "x-api-key", "header_value": "secret123"})
    assert response.status_code == 200
    payload = client.get("/verification/dashboard").get_json()
    assert payload["api_config"]["header_key"] == "x-api-key"
    assert payload["api_config"]["header_value"] == "secret123"

    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"responseData":{"fullName":"API NAME"}}'

    def fake_urlopen(request, timeout):
        captured["headers"] = dict(request.header_items())
        captured["body"] = request.data.decode("utf-8")
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(service, "urlopen", fake_urlopen)
    with app.app_context():
        assert call_verification_api("9692596925") == "API NAME"

    assert captured["headers"]["X-api-key"] == "secret123"
    assert '"mobileNumber": "9692596925"' in captured["body"]


def test_worker_continues_after_api_error(monkeypatch, app):
    with app.app_context():
        db.session.add_all([
            MasterContact(mobile_number="9000000003", full_name="Retry", tag="V", full_address="Address"),
            MasterContact(mobile_number="9000000004", full_name="Good", tag="V", full_address="Address"),
        ])
        db.session.commit()
        calls = []

        def fake_api(mobile):
            calls.append(mobile)
            if mobile == "9000000003":
                raise TimeoutError("slow api")
            return "GOOD NAME"

        monkeypatch.setattr(service, "call_verification_api", fake_api)
        monkeypatch.setattr(service.time, "sleep", lambda _delay: None)
        service._stop_event.clear()
        service.worker_loop(app)

        assert calls == ["9000000003", "9000000004"]
        stats = dashboard_payload()
        assert stats["api_error_count"] == 1
        assert stats["total_number_checked"] == 1
        assert stats["total_rows_updated"] == 1
