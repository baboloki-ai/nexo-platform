import asyncio
import logging

from app.services.notification_delivery_service import (
    NotificationDeliveryService,
)
from app.services.notification_service import NotificationService
from app.services.persistent_push_service import PersistentPushNotificationService

logger = logging.getLogger(__name__)

BATCH_SIZE = 1
POLL_INTERVAL_SECONDS = 2


async def notification_delivery_loop(
    stop_event: asyncio.Event,
) -> None:
    """
    Continuously processes persistent notifications.

    Offline recipients are retried automatically.
    """

    logger.info("Persistent notification worker started.")

    while not stop_event.is_set():

        try:
            notifications = await asyncio.to_thread(
                NotificationDeliveryService.claim_batch,
                BATCH_SIZE,
            )

            for notification in notifications:

                if stop_event.is_set():
                    break

                notification_id = notification["id"]
                claim_token = notification["claim_token"]

                try:
                    delivered = await NotificationService._send(
                        notification["recipient"],
                        notification["recipient_id"],
                        notification["payload"],
                    )

                    push_delivered = False
                    notification_payload = notification.get("payload") or {}
                    # Marketplace ride requests already use the dedicated legacy
                    # push path in NotificationService; skip them here to avoid
                    # sending duplicate browser notifications.
                    legacy_driver_ride_push = (
                        notification["recipient"] == "driver"
                        and notification_payload.get("event") == "marketplace_request_created"
                    )
                    if not legacy_driver_ride_push:
                        try:
                            push_delivered = await asyncio.to_thread(
                                PersistentPushNotificationService.send_notification,
                                notification["recipient"],
                                notification["recipient_id"],
                                notification_payload,
                            )
                        except Exception:
                            logger.exception(
                                "Browser push attempt failed for notification %s.",
                                notification_id,
                            )

                    if delivered or push_delivered:
                        await asyncio.to_thread(
                            NotificationDeliveryService.mark_sent,
                            notification_id,
                            claim_token,
                        )
                    else:
                        await asyncio.to_thread(
                            NotificationDeliveryService.schedule_retry,
                            notification_id,
                            claim_token,
                            "Recipient offline or WebSocket/browser push delivery failed.",
                        )

                except Exception as exc:
                    logger.exception(
                        "Notification %s delivery failed.",
                        notification_id,
                    )

                    try:
                        await asyncio.to_thread(
                            NotificationDeliveryService.schedule_retry,
                            notification_id,
                            claim_token,
                            str(exc),
                        )
                    except Exception:
                        logger.exception(
                            "Could not schedule retry for notification %s.",
                            notification_id,
                        )

        except Exception:
            logger.exception(
                "Persistent notification worker encountered an error."
            )

        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=POLL_INTERVAL_SECONDS,
            )
        except asyncio.TimeoutError:
            pass

    logger.info("Persistent notification worker stopped.")