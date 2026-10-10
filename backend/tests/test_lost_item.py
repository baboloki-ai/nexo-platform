from app.models.ride_request import RideRequest


def _create_completed_ride(db_session, passenger, driver, status="completed"):
    ride = RideRequest(
        passenger_id=passenger.id,
        pickup_location="Test Pickup",
        destination="Test Destination",
        proposed_fare=150.0,
        status=status,
        accepted_driver_id=driver.id,
    )
    db_session.add(ride)
    db_session.commit()
    db_session.refresh(ride)
    return ride


def test_passenger_can_report_lost_item(
    authenticated_passenger,
    authenticated_driver,
    db_session,
):
    passenger = authenticated_passenger
    driver = authenticated_driver["user"]

    ride = _create_completed_ride(
        db_session,
        passenger["passenger"],
        driver,
    )

    response = passenger["client"].post(
        "/rides/lost-item",
        headers=passenger["headers"],
        json={
            "ride_id": ride.id,
            "item_type": "Phone",
            "description": "Black phone left on the back seat",
        },
    )

    assert response.status_code == 200, response.text

    data = response.json()
    assert data["ride_id"] == ride.id
    assert data["passenger_id"] == passenger["passenger"].id
    assert data["driver_id"] == driver.id
    assert data["item_type"] == "Phone"
    assert data["status"] == "reported"


def test_lost_item_report_rejected_for_incomplete_ride(
    authenticated_passenger,
    authenticated_driver,
    db_session,
):
    passenger = authenticated_passenger
    driver = authenticated_driver["user"]

    ride = _create_completed_ride(
        db_session,
        passenger["passenger"],
        driver,
        status="in_progress",
    )

    response = passenger["client"].post(
        "/rides/lost-item",
        headers=passenger["headers"],
        json={
            "ride_id": ride.id,
            "item_type": "Wallet",
            "description": "Brown wallet",
        },
    )

    assert response.status_code == 400
    assert "completed ride" in response.json()["detail"]


def test_duplicate_lost_item_report_is_rejected(
    authenticated_passenger,
    authenticated_driver,
    db_session,
):
    passenger = authenticated_passenger
    driver = authenticated_driver["user"]

    ride = _create_completed_ride(
        db_session,
        passenger["passenger"],
        driver,
    )

    payload = {
        "ride_id": ride.id,
        "item_type": "Keys",
        "description": "Set of house keys",
    }

    first_response = passenger["client"].post(
        "/rides/lost-item",
        headers=passenger["headers"],
        json=payload,
    )

    assert first_response.status_code == 200, first_response.text

    second_response = passenger["client"].post(
        "/rides/lost-item",
        headers=passenger["headers"],
        json=payload,
    )

    assert second_response.status_code == 409
