from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Literal

from app import config
from app.database.database import SessionLocal
from app.models.driver_push_subscription import DriverPushSubscription
from app.models.passenger import Passenger
from app.models.passenger_push_subscription import PassengerPushSubscription
from app.services.push_notification_service import PushSubscriptionGone, send_web_push

logger = logging.getLogger(__name__)
Recipient = Literal["driver", "passenger"]
MAX_CONCURRENT_PUSH_DELIVERIES = 10

class PersistentPushNotificationService:
    """Best-effort browser push for persisted NEXO notifications."""

    @staticmethod
    def send_notification(
        recipient: Recipient,
        recipient_id: int,
        payload: dict[str, Any] | None,
    ) -> bool:
        if not config.VAPID_PUBLIC_KEY or not config.VAPID_PRIVATE_KEY:
            return False
        if recipient not in ("driver", "passenger"):
            return False

        payload = payload if isinstance(payload, dict) else {}
        event = str(payload.get("event") or "notification")
        event_label = event.replace("_", " ").strip().capitalize() or "NEXO update"
        ride_id = payload.get("ride_id")

        if recipient == "driver":
            title = f"NEXO — {event_label}"
            if event == "marketplace_request_created":
                target_url = "/driver"
            elif ride_id is not None:
                target_url = f"/driver/ride/{ride_id}"
            else:
                target_url = "/driver/notifications"
        else:
            title = f"NEXO — {event_label}"
            if ride_id is not None:
                target_url = f"/passenger/ride/{ride_id}"
            else:
                target_url = "/passenger/notifications"

        message = str(
            payload.get("message")
            or f"You have a new NEXO update: {event_label}."
        )
        push_payload = json.dumps(
            {
                "type": event,
                "title": title,
                "message": message,
                "url": target_url,
                "ride_id": ride_id,
            }
        )

        db = SessionLocal()
        try:
            if recipient == "driver":
                subscription_model = DriverPushSubscription
                subscriptions = (
                    db.query(DriverPushSubscription)
                    .filter(DriverPushSubscription.driver_id == recipient_id)
                    .order_by(DriverPushSubscription.updated_at.desc())
                    .all()
                )
            else:
                passenger = (
                    db.query(Passenger)
                    .filter(Passenger.id == recipient_id)
                    .first()
                )
                if passenger is None:
                    logger.warning(
                        "Cannot send passenger push: passenger profile %s not found.",
                        recipient_id,
                    )
                    return False
                subscription_model = PassengerPushSubscription
                subscriptions = (
                    db.query(PassengerPushSubscription)
                    .filter(
                        PassengerPushSubscription.user_id == passenger.user_id
                    )
                    .order_by(PassengerPushSubscription.updated_at.desc())
                    .all()
                )

            if not subscriptions:
                return False

            delivered = False
            stale_ids: list[int] = []

            subscription_jobs = [
                (
                    subscription.id,
                    {
                        "endpoint": subscription.endpoint,
                        "keys": {
                            "p256dh": subscription.p256dh,
                            "auth": subscription.auth,
                        },
                    },
                )
                for subscription in subscriptions
            ]

            max_workers = min(
                MAX_CONCURRENT_PUSH_DELIVERIES,
                len(subscription_jobs),
            )

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(
                        send_web_push,
                        subscription_info=subscription_info,
                        payload=push_payload,
                    ): subscription_id
                    for subscription_id, subscription_info in subscription_jobs
                }

                for future in as_completed(futures):
                    subscription_id = futures[future]

                    try:
                        response = future.result()
                        delivered = True

                        status = getattr(response, "status_code", None)
                        logger.info(
                            "Browser push accepted for %s %s subscription %s%s",
                            recipient,
                            recipient_id,
                            subscription_id,
                            f" (HTTP {status})" if status is not None else "",
                        )

                    except PushSubscriptionGone:
                        stale_ids.append(subscription_id)

                    except Exception:
                        logger.exception(
                            "Browser push failed for %s %s subscription %s",
                            recipient,
                            recipient_id,
                            subscription_id,
                        )
            if stale_ids:
                (
                    db.query(subscription_model)
                    .filter(subscription_model.id.in_(stale_ids))
                    .delete(synchronize_session=False)
                )
                db.commit()

            return delivered
        except Exception:
            db.rollback()
            logger.exception(
                "Persistent browser push failed for %s %s",
                recipient,
                recipient_id,
            )
            return False
        finally:
            db.close()
