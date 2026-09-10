import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()


class BaseAppSettings(BaseSettings):
    BASE_URL: str = "http://localhost:8000"
    BASE_DIR: Path = Path(__file__).parent.parent
    PATH_TO_DB: str = str(BASE_DIR / "database" / "cinema.db")
    API_VERSION_PREFIX: str = "/api/v1/cinema"

    EMAIL_HOST: str = os.getenv("EMAIL_HOST", "host")
    EMAIL_PORT: int = int(os.getenv("EMAIL_PORT", 25))
    EMAIL_HOST_USER: str = os.getenv("EMAIL_HOST_USER", "test_user")
    EMAIL_HOST_PASSWORD: str = os.getenv("EMAIL_HOST_PASSWORD", "test_password")
    EMAIL_USE_TLS: bool = os.getenv("EMAIL_USE_TLS", "False").lower() == "true"
    PATH_TO_EMAIL_TEMPLATES_DIR: str = str(BASE_DIR / "notifications" / "templates")
    ACTIVATION_EMAIL_TEMPLATE_NAME: str = "activation_request.html"
    ACTIVATION_COMPLETE_EMAIL_TEMPLATE_NAME: str = "activation_complete.html"
    PASSWORD_RESET_TEMPLATE_NAME: str = "password_reset_request.html"
    PASSWORD_RESET_COMPLETE_TEMPLATE_NAME: str = "password_reset_complete.html"
    REPLY_COMMENT_TEMPLATE_NAME: str = "reply_comment.html"
    LIKE_COMMENT_TEMPLATE_NAME: str = "like_comment.html"
    REMOVE_ITEM_FROM_ORDER_TEMPLATE_NAME: str = "remove_item_from_order.html"
    ORDER_PAYMENT_MISMATCH_REFUND_TEMPLATE_NAME: str = (
        "order_payment_mismatch_refund.html"
    )
    ORDER_PAYMENT_SUCCESS_TEMPLATE_NAME: str = "order_payment_success.html"
    ORDER_PAYMENT_FAILED_TEMPLATE_NAME: str = "order_payment_failed.html"
    ORDER_PAYMENT_EXPIRED_TEMPLATE_NAME: str = "order_payment_expired.html"
    ORDER_PAYMENT_REFUND_TEMPLATE_NAME: str = "order_payment_refund.html"

    MAILHOG_API_PORT: int = int(os.getenv("MAILHOG_API_PORT", 8025))

    S3_STORAGE_HOST: str = os.getenv("MINIO_HOST", "minio-cinema")
    S3_STORAGE_PORT: int = int(os.getenv("MINIO_PORT", 9000))
    S3_STORAGE_ACCESS_KEY: str = os.getenv("MINIO_ROOT_USER", "admin")
    S3_STORAGE_SECRET_KEY: str = os.getenv("MINIO_ROOT_PASSWORD", "password")
    S3_BUCKET_NAME: str = os.getenv("MINIO_STORAGE", "cinema-storage-test")

    @property
    def S3_STORAGE_ENDPOINT(self) -> str:
        return f"http://{self.S3_STORAGE_HOST}:{self.S3_STORAGE_PORT}"

    LOGIN_TIME_DAYS: int = 17

    STRIPE_SECRET_KEY: str = os.getenv("STRIPE_SECRET_KEY", "test_secret_key")
    STRIPE_WEBHOOK_SECRET: str = os.getenv(
        "STRIPE_WEBHOOK_SECRET", "test_webhook_secret"
    )

    POSTGRES_USER: str = os.getenv("POSTGRES_USER", "user")
    POSTGRES_PASSWORD: str = os.getenv("POSTGRES_PASSWORD", "password")
    POSTGRES_HOST: str = os.getenv("POSTGRES_HOST", "localhost")
    POSTGRES_DB_PORT: int = int(os.getenv("POSTGRES_DB_PORT", 5432))
    POSTGRES_DB: str = os.getenv("POSTGRES_DB", "cinema_db")

    CELERY_BROKER_URL: str = os.getenv(
        "CELERY_BROKER_URL", "redis://127.0.0.1:6379/0"
    )
    CELERY_RESULT_BACKEND: str = os.getenv(
        "CELERY_RESULT_BACKEND", "redis://127.0.0.1:6379/1"
    )
    INTERVAL_DELETE_EXPIRED_ACTIVATION_TOKEN: int = int(os.getenv("INTERVAL_DELETE_EXPIRED_ACTIVATION_TOKEN", 60))

    SECRET_KEY_ACCESS: str = str(os.getenv("SECRET_KEY_ACCESS", os.urandom(32)))
    SECRET_KEY_REFRESH: str = str(os.getenv("SECRET_KEY_REFRESH", os.urandom(32)))
    JWT_SIGNING_ALGORITHM: str = os.getenv("JWT_SIGNING_ALGORITHM", "HS256")


def get_settings() -> BaseAppSettings:
    """
    Return application settings.

    Returns:
        BaseAppSettings: Application settings instance.
    """
    return BaseAppSettings()
