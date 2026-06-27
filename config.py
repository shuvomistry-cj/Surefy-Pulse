import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://surefy:surefy@localhost:5432/surefy_pulse",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 100 * 1024 * 1024
    DEFAULT_WORKER_COUNT = int(os.getenv("DEFAULT_WORKER_COUNT", "10"))
    MAX_WORKER_COUNT = 30
    DEFAULT_COUNTRY_CODE = os.getenv("DEFAULT_COUNTRY_CODE", "+91")
    UPLOAD_FOLDER = Path(os.getenv("UPLOAD_FOLDER", BASE_DIR / "instance" / "uploads"))
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", REDIS_URL)
    CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", REDIS_URL)
    CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER")
    PROCESSING_BATCH_SIZE = int(os.getenv("PROCESSING_BATCH_SIZE", "10000"))
    EXPORT_FOLDER = Path(os.getenv("EXPORT_FOLDER", BASE_DIR / "instance" / "exports"))
    VERIFICATION_API_URL = os.getenv("VERIFICATION_API_URL", "https://api.surefy.co/upi/v1/mobile-number")
    VERIFICATION_API_HEADER_KEY = os.getenv("VERIFICATION_API_HEADER_KEY", "")
    VERIFICATION_API_HEADER_VALUE = os.getenv("VERIFICATION_API_HEADER_VALUE", "")
    VERIFICATION_REQUEST_TIMEOUT_SECONDS = float(os.getenv("VERIFICATION_REQUEST_TIMEOUT_SECONDS", "15"))
    VERIFICATION_DELAY_SECONDS = float(os.getenv("VERIFICATION_DELAY_SECONDS", "0.5"))
    VERIFICATION_BACKGROUND_ENABLED = env_bool("VERIFICATION_BACKGROUND_ENABLED", True)


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    VERIFICATION_BACKGROUND_ENABLED = False
