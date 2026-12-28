import pytest

from datetime import datetime, timedelta

from app.services.notification_service import NotificationService
from app.models.notification import Notification
from app.services.notification_delivery_service import (
    NotificationDeliveryService,
)


def test_enqueue_driver_notification(driver_user, db_session):
    payload = {
        "event": "payment_updated",
        "ride_id": 101,
        "payment_id": 55,
        "status": "paid",
    }

    notification_id = NotificationDeliveryService.enqueue(
        recipient="driver",
        recipient_id=driver_user.id,
        payload=payload,
    )

    notification = db_session.query(Notification).filter(
        Notification.id == notification_id
    ).one()

    assert notification.driver_id == driver_user.id
    assert notification.passenger_id is None
    assert notification.event_type == "payment_updated"
    assert notification.payload == payload
    assert notification.status == "pending"
    assert notification.attempts == 0
    assert notification.sent_at is None


def test_enqueue_passenger_notification(passenger_profile, db_session):
    payload = {
        "event": "ride_accepted",
        "ride_id": 202,
        "driver_id": 10,
        "message": "Your driver has accepted the ride.",
    }

    notification_id = NotificationDeliveryService.enqueue(
        recipient="passenger",
        recipient_id=passenger_profile.id,
        payload=payload,
    )

    notification = db_session.query(Notification).filter(
        Notification.id == notification_id
    ).one()

    assert notification.passenger_id == passenger_profile.id
    assert notification.driver_id is None
    assert notification.event_type == "ride_accepted"
    assert notification.payload == payload
    assert notification.status == "pending"
    assert notification.attempts == 0


def test_enqueue_rejects_invalid_recipient():
    with pytest.raises(ValueError, match="Invalid notification recipient"):
        NotificationDeliveryService.enqueue(
            recipient="unknown",
            recipient_id=1,
            payload={"event": "test"},
        )


def test_claim_batch_assigns_claim_token(driver_user):
    payload = {"event": "payment_updated", "ride_id": 301}

    notification_id = NotificationDeliveryService.enqueue(
        recipient="driver",
        recipient_id=driver_user.id,
        payload=payload,
    )

    claimed = NotificationDeliveryService.claim_batch(batch_size=10)

    notification = next(
        item for item in claimed if item["id"] == notification_id
    )

    assert notification["claim_token"]
    assert notification["attempts"] == 1


def test_mark_sent_requires_matching_claim_token(driver_user, db_session):
    notification_id = NotificationDeliveryService.enqueue(
        recipient="driver",
        recipient_id=driver_user.id,
        payload={"event": "payment_updated"},
    )

    claimed = NotificationDeliveryService.claim_batch(batch_size=10)
    item = next(x for x in claimed if x["id"] == notification_id)

    wrong_token_result = NotificationDeliveryService.mark_sent(
        notification_id,
        "wrong-token",
    )
    assert not wrong_token_result

    result = NotificationDeliveryService.mark_sent(
        notification_id,
        item["claim_token"],
    )
    assert result

    db_session.expire_all()

    notification = db_session.query(Notification).filter(
        Notification.id == notification_id
    ).one()

    assert notification.status == "sent"
    assert notification.sent_at is not None
    assert notification.claim_token is None


def test_schedule_retry_requires_matching_claim_token(driver_user, db_session):
    notification_id = NotificationDeliveryService.enqueue(
        recipient="driver",
        recipient_id=driver_user.id,
        payload={"event": "payment_updated"},
    )

    claimed = NotificationDeliveryService.claim_batch(batch_size=10)
    item = next(x for x in claimed if x["id"] == notification_id)

    wrong_token_result = NotificationDeliveryService.schedule_retry(
        notification_id,
        "wrong-token",
        "Test failure",
    )
    assert not wrong_token_result

    result = NotificationDeliveryService.schedule_retry(
        notification_id,
        item["claim_token"],
        "Test failure",
    )
    assert result

    db_session.expire_all()

    notification = db_session.query(Notification).filter(
        Notification.id == notification_id
    ).one()

    assert notification.status == "pending"
    assert notification.attempts == 1
    assert notification.next_attempt_at is not None
    assert notification.claim_token is None


def test_old_claim_cannot_update_reclaimed_notification(driver_user):
    notification_id = NotificationDeliveryService.enqueue(
        recipient="driver",
        recipient_id=driver_user.id,
        payload={"event": "payment_updated"},
    )

    first_batch = NotificationDeliveryService.claim_batch(batch_size=10)

    first_claim = next(
        x for x in first_batch if x["id"] == notification_id
    )

    from app.database.database import SessionLocal

    db = SessionLocal()

    try:
        notification = db.query(Notification).filter(
            Notification.id == notification_id
        ).one()

        notification.locked_until = (
            datetime.utcnow() - timedelta(seconds=1)
        )

        db.commit()

    finally:
        db.close()

    second_batch = NotificationDeliveryService.claim_batch(batch_size=10)

    second_claim = next(
        x for x in second_batch if x["id"] == notification_id
    )

    assert first_claim["claim_token"] != second_claim["claim_token"]

    old_result = NotificationDeliveryService.mark_sent(
        notification_id,
        first_claim["claim_token"],
    )

    assert not old_result

    new_result = NotificationDeliveryService.mark_sent(
        notification_id,
        second_claim["claim_token"],
    )

    assert new_result


def test_payment_update_queues_passenger_notification(
    passenger_profile,
    monkeypatch,
):
    queued = []

    def fake_enqueue(recipient, recipient_id, payload):
        queued.append((recipient, recipient_id, payload))
        return 1

    monkeypatch.setattr(
        NotificationDeliveryService,
        "enqueue",
        staticmethod(fake_enqueue),
    )

    NotificationService.notify_payment_updated(
        passenger_id=passenger_profile.id,
        driver_id=None,
        ride_id=101,
        payment_id=55,
        status="paid",
    )

    assert len(queued) == 1

    recipient, recipient_id, payload = queued[0]

    assert recipient == "passenger"
    assert recipient_id == passenger_profile.id

    assert payload == {
        "event": "payment_updated",
        "ride_id": 101,
        "payment_id": 55,
        "status": "paid",
    }


def test_payment_update_queues_passenger_and_driver_notifications(
    passenger_profile,
    driver_user,
    monkeypatch,
):
    queued = []

    def fake_enqueue(recipient, recipient_id, payload):
        queued.append((recipient, recipient_id, payload))
        return 1

    monkeypatch.setattr(
        NotificationDeliveryService,
        "enqueue",
        staticmethod(fake_enqueue),
    )

    NotificationService.notify_payment_updated(
        passenger_id=passenger_profile.id,
        driver_id=driver_user.id,
        ride_id=202,
        payment_id=66,
        status="paid",
    )

    assert len(queued) == 2

    assert queued[0][0] == "passenger"
    assert queued[0][1] == passenger_profile.id

    assert queued[1][0] == "driver"
    assert queued[1][1] == driver_user.id

    assert queued[0][2] == queued[1][2]
    assert queued[0][2]["event"] == "payment_updated"


def test_enqueue_in_session_does_not_commit(driver_user, db_session):
    payload = {
        "event": "payment_updated",
        "ride_id": 501,
        "payment_id": 77,
        "status": "paid",
    }

    notification_id = NotificationDeliveryService.enqueue_in_session(
        db=db_session,
        recipient="driver",
        recipient_id=driver_user.id,
        payload=payload,
    )

    notification = db_session.query(Notification).filter(
        Notification.id == notification_id
    ).one()

    assert notification.driver_id == driver_user.id
    assert notification.passenger_id is None
    assert notification.event_type == "payment_updated"
    assert notification.payload == payload
    assert notification.status == "pending"
    assert notification.attempts == 0

    # The caller controls the transaction.
    db_session.rollback()

    notification = db_session.query(Notification).filter(
        Notification.id == notification_id
    ).one_or_none()

    assert notification is None
def test_queue_payment_updated_creates_passenger_and_driver_notifications(
    passenger_profile,
    driver_user,
    db_session,
):
    NotificationService.queue_payment_updated(
        db=db_session,
        passenger_id=passenger_profile.id,
        driver_id=driver_user.id,
        ride_id=601,
        payment_id=88,
        status="paid",
    )

    notifications = db_session.query(Notification).filter(
        Notification.event_type == "payment_updated",
        Notification.payload["payment_id"].as_integer() == 88,
    ).all()

    assert len(notifications) == 2

    passenger_notification = next(
        n for n in notifications
        if n.passenger_id == passenger_profile.id
    )

    driver_notification = next(
        n for n in notifications
        if n.driver_id == driver_user.id
    )

    assert passenger_notification.status == "pending"
    assert driver_notification.status == "pending"
    assert passenger_notification.payload == driver_notification.payload


def test_queue_payment_updated_without_driver(
    passenger_profile,
    db_session,
):
    NotificationService.queue_payment_updated(
        db=db_session,
        passenger_id=passenger_profile.id,
        driver_id=None,
        ride_id=602,
        payment_id=89,
        status="paid",
    )

    notification = db_session.query(Notification).filter(
        Notification.event_type == "payment_updated",
        Notification.payload["payment_id"].as_integer() == 89,
    ).one()

    assert notification.passenger_id == passenger_profile.id
    assert notification.driver_id is None
    assert notification.status == "pending"
