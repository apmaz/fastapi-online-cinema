from celery import Celery
from dotenv import load_dotenv
from src.config import get_settings

load_dotenv()

settings = get_settings()


celery = Celery(
    "online_cinema_app",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

import src.celery.tasks

celery.conf.beat_schedule = {
    "delete_expired_activation_token": {
        "task": "src.celery.tasks.delete_expired_activation_token",
        "schedule": settings.INTERVAL_DELETE_EXPIRED_ACTIVATION_TOKEN,
    }
}
