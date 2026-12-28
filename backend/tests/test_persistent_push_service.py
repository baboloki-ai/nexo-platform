import threading
from unittest.mock import patch

from app.models.driver_push_subscription import DriverPushSubscription
from app.services.persistent_push_service import (
    PersistentPushNotificationService,
)
from app.services.push_notification_service import PushSubscriptionGone


def test_driver_push_attempts_all_registered_devices(
    driver_user,
    db_session,
    monkeypatch,
):
    monkeypatch.setattr("app.config.VAPID_PUBLIC_KEY", "test-public-key")
    monkeypatch.setattr("app.config.VAPID_PRIVATE_KEY", "test-private-key")

    endpoints = [
        "https://push.example.test/device-1",
        "https://push.example.test/device-2",
        "https://push.example.test/device-3",
    ]

    for endpoint in endpoints:
        db_session.add(
            DriverPushSubscription(
                driver_id=driver_user.id,
                endpoint=endpoint,
                p256dh="test-p256dh",
                auth="test-auth",
            )
        )

    db_session.commit()

    with patch(
        "app.services.persistent_push_service.send_web_push"
    ) as send_push:
        result = PersistentPushNotificationService.send_notification(
            "driver",
            driver_user.id,
            {"event": "payment_updated"},
        )

    assert result is True
    assert send_push.call_count == 3
def test_stale_subscription_is_removed_without_blocking_delivery(
    driver_user,
    db_session,
    monkeypatch,
):
    monkeypatch.setattr("app.config.VAPID_PUBLIC_KEY", "test-public-key")
    monkeypatch.setattr("app.config.VAPID_PRIVATE_KEY", "test-private-key")

    stale = DriverPushSubscription(
        driver_id=driver_user.id,
        endpoint="https://push.example.test/stale",
        p256dh="test-p256dh",
        auth="test-auth",
    )

    healthy = DriverPushSubscription(
        driver_id=driver_user.id,
        endpoint="https://push.example.test/healthy",
        p256dh="test-p256dh",
        auth="test-auth",
    )

    db_session.add_all([stale, healthy])
    db_session.commit()

    stale_id = stale.id

    def fake_push(*, subscription_info, payload):
        if subscription_info["endpoint"].endswith("/stale"):
            raise PushSubscriptionGone()
        return None

    with patch(
        "app.services.persistent_push_service.send_web_push",
        side_effect=fake_push,
    ):
        result = PersistentPushNotificationService.send_notification(
            "driver",
            driver_user.id,
            {"event": "payment_updated"},
        )

    assert result is True

    remaining = (
        db_session.query(DriverPushSubscription)
        .filter(DriverPushSubscription.id == stale_id)
        .first()
    )

    assert remaining is None
def test_push_delivery_processes_devices_concurrently(
    driver_user,
    db_session,
    monkeypatch,
):
    monkeypatch.setattr("app.config.VAPID_PUBLIC_KEY", "test-public-key")
    monkeypatch.setattr("app.config.VAPID_PRIVATE_KEY", "test-private-key")

    for number in range(2):
        db_session.add(
            DriverPushSubscription(
                driver_id=driver_user.id,
                endpoint=f"https://push.example.test/concurrent-{number}",
                p256dh="test-p256dh",
                auth="test-auth",
            )
        )

    db_session.commit()

    barrier = threading.Barrier(2)

    def fake_push(*, subscription_info, payload):
        barrier.wait(timeout=3)
        return None

    with patch(
        "app.services.persistent_push_service.send_web_push",
        side_effect=fake_push,
    ):
        result = PersistentPushNotificationService.send_notification(
            "driver",
            driver_user.id,
            {"event": "payment_updated"},
        )

    assert result is True