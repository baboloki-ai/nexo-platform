
import pytest
from sqlalchemy.orm import Session

from app.models.passenger_push_subscription import PassengerPushSubscription

TEST_VAPID_PUBLIC_KEY = (
    "BNjykSS5koqp_2RrF5JDAmwqmX4udb2-cQBK5CsQNT9pRfIhAOcP9zl4oGQbHHOn"
    "V28OHqCw8XNpg6eyuwL24sM"
)

ENDPOINT = "https://push.example.test/subscription/passenger-a"

PUSH_BODY = {
    "endpoint": ENDPOINT,
    "keys": {
        "p256dh": "BLTexampleP256dhKeyForTestsOnlyNotARealBrowserKeyxx",
        "auth": "dGVzdEF1dGhLZXkxMjM",
    },
}


@pytest.fixture(autouse=True)
def configure_vapid(monkeypatch):
    monkeypatch.setattr(
        "app.config.VAPID_PUBLIC_KEY",
        TEST_VAPID_PUBLIC_KEY,
    )


def test_passenger_can_get_vapid_public_key(authenticated_passenger):
    response = authenticated_passenger["client"].get(
        "/passengers/push/vapid-public-key",
        headers=authenticated_passenger["headers"],
    )

    assert response.status_code == 200
    assert response.json()["vapid_public_key"] == TEST_VAPID_PUBLIC_KEY


def test_unauthenticated_user_cannot_get_vapid_key(client):
    response = client.get("/passengers/push/vapid-public-key")

    assert response.status_code == 401


def test_driver_cannot_access_passenger_push_endpoints(authenticated_driver):
    client = authenticated_driver["client"]
    headers = authenticated_driver["headers"]

    key_response = client.get(
        "/passengers/push/vapid-public-key",
        headers=headers,
    )
    subscription_response = client.post(
        "/passengers/push/subscriptions",
        headers=headers,
        json=PUSH_BODY,
    )

    assert key_response.status_code == 403
    assert subscription_response.status_code == 403


def test_passenger_can_register_push_subscription(
    authenticated_passenger,
    db_session: Session,
):
    client = authenticated_passenger["client"]
    headers = authenticated_passenger["headers"]
    passenger_id = authenticated_passenger["user"].id

    response = client.post(
        "/passengers/push/subscriptions",
        headers=headers,
        json=PUSH_BODY,
    )

    assert response.status_code == 200, response.text
    assert response.json()["user_id"] == passenger_id
    assert response.json()["endpoint"] == ENDPOINT

    subscription = (
        db_session.query(PassengerPushSubscription)
        .filter(PassengerPushSubscription.endpoint == ENDPOINT)
        .one()
    )

    assert subscription.user_id == passenger_id
    assert subscription.p256dh == PUSH_BODY["keys"]["p256dh"]
    assert subscription.auth == PUSH_BODY["keys"]["auth"]


def test_passenger_can_delete_own_push_subscription(
    authenticated_passenger,
    db_session: Session,
):
    client = authenticated_passenger["client"]
    headers = authenticated_passenger["headers"]
    passenger_id = authenticated_passenger["user"].id

    registered = client.post(
        "/passengers/push/subscriptions",
        headers=headers,
        json=PUSH_BODY,
    )
    assert registered.status_code == 200, registered.text

    response = client.request(
        "DELETE",
        "/passengers/push/subscriptions",
        headers=headers,
        json={"endpoint": ENDPOINT},
    )

    assert response.status_code == 200, response.text
    assert response.json()["user_id"] == passenger_id

    remaining = (
        db_session.query(PassengerPushSubscription)
        .filter(PassengerPushSubscription.endpoint == ENDPOINT)
        .count()
    )
    assert remaining == 0


def test_passenger_cannot_delete_another_passengers_subscription(
    authenticated_passenger,
    db_session: Session,
):
    from app.models.user import User
    from app.utils.security import hash_password

    other_passenger = User(
        full_name="Other Passenger",
        phone_number="+15550000999",
        email="other.passenger.push@test.nexo",
        password=hash_password("OtherPassenger123!"),
        role="passenger",
    )
    db_session.add(other_passenger)
    db_session.flush()

    db_session.add(
        PassengerPushSubscription(
            user_id=other_passenger.id,
            endpoint=ENDPOINT,
            p256dh=PUSH_BODY["keys"]["p256dh"],
            auth=PUSH_BODY["keys"]["auth"],
        )
    )
    db_session.commit()

    response = authenticated_passenger["client"].request(
        "DELETE",
        "/passengers/push/subscriptions",
        headers=authenticated_passenger["headers"],
        json={"endpoint": ENDPOINT},
    )

    assert response.status_code == 404

    remaining = (
        db_session.query(PassengerPushSubscription)
        .filter(PassengerPushSubscription.endpoint == ENDPOINT)
        .one()
    )
    assert remaining.user_id == other_passenger.id
