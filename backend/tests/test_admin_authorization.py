import pytest
from fastapi import HTTPException

from app.models.user import User
from app.models.vehicle import Vehicle
from app.utils.dependencies import require_admin
from app.utils.jwt import create_access_token
from app.utils.security import hash_password


@pytest.fixture
def admin_user(db_session):
    admin = User(
        full_name="Test Administrator",
        phone_number="+15550000999",
        email="admin@test.nexo",
        password=hash_password("TestAdmin123!"),
        role="admin",
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    return admin


def _auth_headers(user):
    token = create_access_token(
        data={
            "sub": str(user.id),
            "email": user.email,
            "role": user.role,
        }
    )
    return {"Authorization": f"Bearer {token}"}


def test_admin_user_is_allowed(admin_user):
    result = require_admin(admin_user)
    assert result.id == admin_user.id
    assert result.role == "admin"


def test_passenger_is_denied_admin_access(passenger_user):
    with pytest.raises(HTTPException) as exc:
        require_admin(passenger_user)
    assert exc.value.status_code == 403


def test_driver_is_denied_admin_access(driver_user):
    with pytest.raises(HTTPException) as exc:
        require_admin(driver_user)
    assert exc.value.status_code == 403


def test_admin_can_list_drivers_and_vehicles(
    client, admin_user, driver_user
):
    headers = _auth_headers(admin_user)

    drivers_response = client.get(
        "/admin/drivers", headers=headers
    )
    vehicles_response = client.get(
        "/admin/vehicles", headers=headers
    )

    assert drivers_response.status_code == 200
    assert vehicles_response.status_code == 200

    assert any(
        driver["id"] == driver_user.id
        for driver in drivers_response.json()
    )

    assert any(
        vehicle["driver_id"] == driver_user.id
        for vehicle in vehicles_response.json()
    )


def test_admin_can_update_driver_verification(
    client, admin_user, driver_user
):
    response = client.patch(
        f"/admin/drivers/{driver_user.id}/verification",
        headers=_auth_headers(admin_user),
        json={"status": "rejected"},
    )

    assert response.status_code == 200
    assert response.json()["verification_status"] == "rejected"


def test_admin_can_update_vehicle_verification(
    client, db_session, admin_user, driver_user
):
    vehicle = (
        db_session.query(Vehicle)
        .filter(Vehicle.driver_id == driver_user.id)
        .first()
    )

    response = client.patch(
        f"/admin/vehicles/{vehicle.id}/verification",
        headers=_auth_headers(admin_user),
        json={"status": "rejected"},
    )

    assert response.status_code == 200
    assert response.json()["verification_status"] == "rejected"


@pytest.mark.parametrize(
    "path",
    ["/admin/drivers", "/admin/vehicles"],
)
def test_unauthenticated_user_cannot_access_admin_lists(
    client, path
):
    response = client.get(path)
    assert response.status_code == 401


@pytest.mark.parametrize(
    "user_fixture",
    ["passenger_user", "driver_user"],
)
@pytest.mark.parametrize(
    "path",
    ["/admin/drivers", "/admin/vehicles"],
)
def test_non_admin_cannot_access_admin_lists(
    client, request, user_fixture, path
):
    user = request.getfixturevalue(user_fixture)

    response = client.get(
        path,
        headers=_auth_headers(user),
    )

    assert response.status_code == 403