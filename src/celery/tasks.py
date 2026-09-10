from datetime import datetime, timezone

from sqlalchemy.orm import Session

from src.models import ActivationTokenModel
from src.celery.app import celery
from src.database.session_postgresql import SyncPostgresqlSessionLocal as SessionLocal


@celery.task
def delete_expired_activation_token():
    db: Session = SessionLocal()

    try:
        now_utc = datetime.now(timezone.utc)

        tokens = (
            db.query(ActivationTokenModel)
            .filter(ActivationTokenModel.expires_at < now_utc)
            .all()
        )

        if tokens:
            count = 0
            for token in tokens:
                db.delete(token)
                count += 1
            db.commit()
            print(f"All expired activation token deleted: {count} item(s)")
        else:
            print("No expired activation token found")

    finally:
        db.close()
