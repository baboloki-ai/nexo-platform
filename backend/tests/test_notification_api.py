from datetime import datetime, timedelta

from app.models.notification import Notification
from app.models.passenger import Passenger


def _add_notification(
    db_session,
    *,
    passenger_id=None,
    driver_id=None,
    created_at=None,
    is_read=False,
):
    timestamp = created_at or datetime.utcnow()

    notification = Notification(
        passenger_id=passenger_id,
        driver_id=driver_id,
        event_type="test_notification",
        message="Test notification",
        payload={"event": "test_notification"},
        status="sent",
        attempts=1,
        created_at=timestamp,
        is_read=is_read,
        read_at=timestamp if is_read else None,
    )

    db_session.add(notification)
    db_session.commit()
    db_session.refresh(notification)

    return notification


def _add_second_passenger_profile(db_session, user_id):
    profile = Passenger(
        user_id=user_id,
        first_name="Second",
        last_name="Passenger",
        phone="+15550000004",
        email="passenger.second@test.nexo",
    )

    db_session.add(profile)
    db_session.commit()
    db_session.refresh(profile)

    return profile


def test_passenger_can_list_notifications_from_all_own_profiles(
    authenticated_passenger,
    driver_user,
    db_session,
):
    passenger = authenticated_passenger["passenger"]
    user_id = authenticated_passenger["user"].id

    second_profile = _add_second_passenger_profile(
        db_session,
        user_id,
    )

    first = _add_notification(
        db_session,
        passenger_id=passenger.id,
    )

    second = _add_notification(
        db_session,
        passenger_id=second_profile.id,
    )

    _add_notification(
        db_session,
        driver_id=driver_user.id,
    )

    response = authenticated_passenger["client"].get(
        "/notifications",
        headers=authenticated_passenger["headers"],
    )

    assert response.status_code == 200

    data = response.json()

    returned_ids = {item["id"] for item in data["items"]}

    assert returned_ids == {first.id, second.id}
    assert data["total"] == 2


def test_driver_only_sees_own_notifications(
    authenticated_driver,
    passenger_profile,
    db_session,
):
    driver = authenticated_driver["user"]

    own_notification = _add_notification(
        db_session,
        driver_id=driver.id,
    )

    _add_notification(
        db_session,
        passenger_id=passenger_profile.id,
    )

    response = authenticated_driver["client"].get(
        "/notifications",
        headers=authenticated_driver["headers"],
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data["items"]) == 1
    assert data["items"][0]["id"] == own_notification.id


def test_notification_history_pagination(
    authenticated_passenger,
    db_session,
):
    passenger = authenticated_passenger["passenger"]
    now = datetime.utcnow()

    oldest = _add_notification(
        db_session,
        passenger_id=passenger.id,
        created_at=now - timedelta(minutes=2),
    )

    middle = _add_notification(
        db_session,
        passenger_id=passenger.id,
        created_at=now - timedelta(minutes=1),
    )

    _add_notification(
        db_session,
        passenger_id=passenger.id,
        created_at=now,
    )

    response = authenticated_passenger["client"].get(
        "/notifications?limit=2&offset=1",
        headers=authenticated_passenger["headers"],
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 3
    assert data["limit"] == 2
    assert data["offset"] == 1

    assert [
        item["id"] for item in data["items"]
    ] == [middle.id, oldest.id]


def test_unread_count_only_counts_own_unread_notifications(
    authenticated_passenger,
    driver_user,
    db_session,
):
    passenger = authenticated_passenger["passenger"]

    second_profile = _add_second_passenger_profile(
        db_session,
        authenticated_passenger["user"].id,
    )

    _add_notification(
        db_session,
        passenger_id=passenger.id,
    )

    _add_notification(
        db_session,
        passenger_id=second_profile.id,
    )

    _add_notification(
        db_session,
        passenger_id=passenger.id,
        is_read=True,
    )

    _add_notification(
        db_session,
        driver_id=driver_user.id,
    )

    response = authenticated_passenger["client"].get(
        "/notifications/unread-count",
        headers=authenticated_passenger["headers"],
    )

    assert response.status_code == 200
    assert response.json()["unread_count"] == 2


def test_mark_notification_read_and_idempotency(
    authenticated_passenger,
    db_session,
):
    passenger = authenticated_passenger["passenger"]

    notification = _add_notification(
        db_session,
        passenger_id=passenger.id,
    )

    url = f"/notifications/{notification.id}/read"
    headers = authenticated_passenger["headers"]

    first_response = authenticated_passenger["client"].patch(
        url,
        headers=headers,
    )

    assert first_response.status_code == 200
    assert first_response.json()["updated_count"] == 1

    db_session.refresh(notification)

    assert notification.is_read is True
    assert notification.read_at is not None

    second_response = authenticated_passenger["client"].patch(
        url,
        headers=headers,
    )

    assert second_response.status_code == 200
    assert second_response.json()["updated_count"] == 0


def test_passenger_cannot_mark_driver_notification_read(
    authenticated_passenger,
    driver_user,
    db_session,
):
    notification = _add_notification(
        db_session,
        driver_id=driver_user.id,
    )

    response = authenticated_passenger["client"].patch(
        f"/notifications/{notification.id}/read",
        headers=authenticated_passenger["headers"],
    )

    assert response.status_code == 404

    db_session.refresh(notification)

    assert notification.is_read is False


def test_mark_all_notifications_read_respects_ownership(
    authenticated_passenger,
    driver_user,
    db_session,
):
    passenger = authenticated_passenger["passenger"]

    first = _add_notification(
        db_session,
        passenger_id=passenger.id,
    )

    second = _add_notification(
        db_session,
        passenger_id=passenger.id,
    )

    already_read = _add_notification(
        db_session,
        passenger_id=passenger.id,
        is_read=True,
    )

    another_recipient = _add_notification(
        db_session,
        driver_id=driver_user.id,
    )

    response = authenticated_passenger["client"].patch(
        "/notifications/read-all",
        headers=authenticated_passenger["headers"],
    )

    assert response.status_code == 200
    assert response.json()["updated_count"] == 2

    db_session.refresh(first)
    db_session.refresh(second)
    db_session.refresh(already_read)
    db_session.refresh(another_recipient)

    assert first.is_read is True
    assert second.is_read is True
    assert already_read.is_read is True

    # Another user's notification must remain untouched.
    assert another_recipient.is_read is False