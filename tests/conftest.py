import pytest

from app import create_app
from app.extensions import db
from config import TestConfig


@pytest.fixture()
def app(tmp_path):
    app = create_app(TestConfig)
    app.config.update(
        UPLOAD_FOLDER=tmp_path / "uploads",
        EXPORT_FOLDER=tmp_path / "exports",
        REDIS_URL="redis://127.0.0.1:6399/15",
    )
    with app.app_context():
        db.create_all()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()
