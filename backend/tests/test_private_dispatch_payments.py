from decimal import Decimal

import pytest

from app.constants.payment import (
    PaymentMethod,
    PaymentProviderName,
    PaymentStatus,
)
from app.constants.ride_offer_status import RideOfferStatus
from app.constants.ride_status import RideStatus
from app.models.payment import Payment
from app.models.ride_offer import RideOffer
from app.models.ride_request import RideRequest
from app.models.user import User


def seed_private_dispatch_ride(
    db_session,
    passenger_profile,
    driver_user,
    payment_method,
):
    driver_user.availability_status = "reserved"

    ride = RideRequest(
        passenger_id=passenger_profile.id,
        pickup_location="Sandton City Pickup",
        pickup_latitude=-26.2041,
        pickup_longitude=28.0473,
        destination="OR Tambo Destination",
        destination_latitude=-26.1330,
        destination_longitude=28.2420,
        proposed_fare=150.0,
        payment_method=payment_method,
        status=RideStatus.PENDING_DRIVER_ACCEPTANCE,
        accepted_driver_id=driver_user.id,
    )

    db_session.add(ride)
    db_session.commit()
    db_session.refresh(ride)

    offer = RideOffer(
        ride_id=ride.id,
        driver_id=driver_user.id,
        status=RideOfferStatus.PENDING,
    )

    db_session.add(offer)
    db_session.commit()

    return ride


@pytest.mark.parametrize(
    ("payment_method", "expected_provider"),
    [
        (PaymentMethod.CASH, PaymentProviderName.NEXO_CASH),
        (PaymentMethod.ONLINE_CARD, PaymentProviderName.DPO),
    ],
)
def test_private_dispatch_acceptance_creates_correct_payment(
    authenticated_driver,
    passenger_profile,
    db_session,
    payment_method,
    expected_provider,
):
    driver = authenticated_driver["user"]
    client = authenticated_driver["client"]
    headers = authenticated_driver["headers"]

    ride = seed_private_dispatch_ride(
        db_session,
        passenger_profile,
        driver,
        payment_method,
    )

    response = client.put(
        f"/rides/{ride.id}/accept",
        headers=headers,
    )

    assert response.status_code == 200, response.text

    db_session.expire_all()

    accepted_ride = db_session.get(RideRequest, ride.id)

    assert accepted_ride.status == RideStatus.ACCEPTED
    assert Decimal(str(accepted_ride.agreed_fare)) == Decimal("150.00")

    payments = (
        db_session.query(Payment)
        .filter(Payment.ride_id == ride.id)
        .all()
    )

    assert len(payments) == 1

    payment = payments[0]

    assert payment.method == payment_method
    assert payment.provider == expected_provider
    assert payment.status == PaymentStatus.PENDING
    assert payment.amount == Decimal("150.00")
    assert payment.currency == "BWP"


@pytest.mark.parametrize(
    "payment_method",
    [
        PaymentMethod.CASH,
        PaymentMethod.ONLINE_CARD,
    ],
)
def test_repeated_private_dispatch_acceptance_does_not_duplicate_payment(
    authenticated_driver,
    passenger_profile,
    db_session,
    payment_method,
):
    driver = authenticated_driver["user"]
    client = authenticated_driver["client"]
    headers = authenticated_driver["headers"]

    ride = seed_private_dispatch_ride(
        db_session,
        passenger_profile,
        driver,
        payment_method,
    )

    first_response = client.put(
        f"/rides/{ride.id}/accept",
        headers=headers,
    )

    assert first_response.status_code == 200, first_response.text

    second_response = client.put(
        f"/rides/{ride.id}/accept",
        headers=headers,
    )

    assert second_response.status_code in (400, 404, 409)

    payment_count = (
        db_session.query(Payment)
        .filter(Payment.ride_id == ride.id)
        .count()
    )

    assert payment_count == 1