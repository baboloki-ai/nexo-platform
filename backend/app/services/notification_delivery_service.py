import logging
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import and_, or_

from app.database.database import SessionLocal
from app.models.notification import Notification

logger = logging.getLogger(__name__)


class NotificationDeliveryService:
    """
    Persistent notification storage and delivery tracking.

    Uses claim tokens to prevent expired workers from modifying
    notifications claimed by another worker.
    """

    MAX_ATTEMPTS = 8
    LOCK_SECONDS = 60
    MAX_BATCH_SIZE = 500

    RETRY_DELAYS_SECONDS = (
        5,
        15,
        30,
        60,
        120,
        300,
        600,
        1800,
    )
    @staticmethod
    def enqueue_in_session(
        db,
        recipient: str,
        recipient_id: int,
        payload: dict[str, Any],
    ) -> int:
        """
        Add a notification to the caller's existing database transaction.

        Does not commit or rollback. Transaction ownership remains
        with the calling service.
        """
        if recipient not in ("driver", "passenger"):
            raise ValueError("Invalid notification recipient.")

        if not isinstance(payload, dict):
            raise ValueError("Notification payload must be a dictionary.")

        event_type = str(payload.get("event", "notification"))
        message = str(payload.get("message") or event_type)

        notification = Notification(
            driver_id=recipient_id if recipient == "driver" else None,
            passenger_id=recipient_id if recipient == "passenger" else None,
            event_type=event_type,
            message=message,
            payload=payload,
            status="pending",
            attempts=0,
        )

        db.add(notification)
        db.flush()

        logger.info(
            "Notification %s added to transaction for %s %s",
            notification.id,
            recipient,
            recipient_id,
        )

        return notification.id
    @staticmethod
    def enqueue(
        recipient: str,
        recipient_id: int,
        payload: dict[str, Any],
    ) -> int:

        if recipient not in ("driver", "passenger"):
            raise ValueError("Invalid notification recipient.")

        if not isinstance(payload, dict):
            raise ValueError("Notification payload must be a dictionary.")

        db = SessionLocal()

        try:
            event_type = str(payload.get("event", "notification"))
            message = str(payload.get("message") or event_type)

            notification = Notification(
                driver_id=recipient_id if recipient == "driver" else None,
                passenger_id=recipient_id if recipient == "passenger" else None,
                event_type=event_type,
                message=message,
                payload=payload,
                status="pending",
                attempts=0,
            )

            db.add(notification)
            db.commit()
            db.refresh(notification)

            logger.info(
                "Notification %s queued for %s %s",
                notification.id,
                recipient,
                recipient_id,
            )

            return notification.id

        except Exception:
            db.rollback()
            logger.exception("Failed to enqueue notification.")
            raise

        finally:
            db.close()

    @classmethod
    def claim_batch(
        cls,
        batch_size: int = 50,
    ) -> list[dict[str, Any]]:

        if not isinstance(batch_size, int) or not 1 <= batch_size <= cls.MAX_BATCH_SIZE:
            raise ValueError(
                f"batch_size must be between 1 and {cls.MAX_BATCH_SIZE}."
            )

        db = SessionLocal()
        now = datetime.utcnow()

        try:
            pending_due = and_(
                Notification.status == "pending",
                or_(
                    Notification.next_attempt_at.is_(None),
                    Notification.next_attempt_at <= now,
                ),
            )

            expired_processing = and_(
                Notification.status == "processing",
                or_(
                    Notification.locked_until.is_(None),
                    Notification.locked_until <= now,
                ),
            )

            notifications = (
                db.query(Notification)
                .filter(or_(pending_due, expired_processing))
                .order_by(Notification.created_at.asc())
                .limit(batch_size)
                .with_for_update(skip_locked=True)
                .all()
            )

            claimed = []

            for notification in notifications:

                if notification.attempts >= cls.MAX_ATTEMPTS:
                    notification.status = "failed"
                    notification.locked_until = None
                    notification.claim_token = None
                    notification.next_attempt_at = None
                    continue

                token = str(uuid4())

                notification.status = "processing"
                notification.attempts += 1
                notification.locked_until = (
                    now + timedelta(seconds=cls.LOCK_SECONDS)
                )
                notification.claim_token = token

                recipient = (
                    "driver"
                    if notification.driver_id is not None
                    else "passenger"
                )

                recipient_id = (
                    notification.driver_id
                    if recipient == "driver"
                    else notification.passenger_id
                )

                claimed.append({
                    "id": notification.id,
                    "recipient": recipient,
                    "recipient_id": recipient_id,
                    "payload": notification.payload or {},
                    "attempts": notification.attempts,
                    "claim_token": token,
                })

            db.commit()
            return claimed

        except Exception:
            db.rollback()
            logger.exception("Failed to claim pending notifications.")
            raise

        finally:
            db.close()

    @staticmethod
    def mark_sent(
        notification_id: int,
        claim_token: str,
    ) -> bool:

        db = SessionLocal()

        try:
            notification = (
                db.query(Notification)
                .filter(
                    Notification.id == notification_id,
                    Notification.status == "processing",
                    Notification.claim_token == claim_token,
                )
                .first()
            )

            if notification is None:
                return False

            notification.status = "sent"
            notification.sent_at = datetime.utcnow()
            notification.locked_until = None
            notification.claim_token = None
            notification.next_attempt_at = None
            notification.last_error = None

            db.commit()

            logger.info(
                "Notification %s successfully delivered.",
                notification_id,
            )

            return True

        except Exception:
            db.rollback()
            logger.exception("Failed to mark notification as sent.")
            raise

        finally:
            db.close()

    @classmethod
    def schedule_retry(
        cls,
        notification_id: int,
        claim_token: str,
        error: str,
    ) -> str | None:

        db = SessionLocal()

        try:
            notification = (
                db.query(Notification)
                .filter(
                    Notification.id == notification_id,
                    Notification.status == "processing",
                    Notification.claim_token == claim_token,
                )
                .first()
            )

            if notification is None:
                return None

            notification.last_error = str(error)[:4000]
            notification.locked_until = None
            notification.claim_token = None

            if notification.attempts >= cls.MAX_ATTEMPTS:
                notification.status = "failed"
                notification.next_attempt_at = None
                result = "failed"

                logger.error(
                    "Notification %s permanently failed.",
                    notification_id,
                )

            else:
                delay_index = min(
                    max(notification.attempts - 1, 0),
                    len(cls.RETRY_DELAYS_SECONDS) - 1,
                )

                delay = cls.RETRY_DELAYS_SECONDS[delay_index]

                notification.status = "pending"
                notification.next_attempt_at = (
                    datetime.utcnow() + timedelta(seconds=delay)
                )

                result = "pending"

                logger.warning(
                    "Notification %s scheduled for retry in %s seconds.",
                    notification_id,
                    delay,
                )

            db.commit()
            return result

        except Exception:
            db.rollback()
            logger.exception("Failed to schedule notification retry.")
            raise

        finally:
            db.close()