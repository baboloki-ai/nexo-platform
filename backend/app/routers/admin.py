from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.constants.verification import VerificationStatus
from app.database.dependencies import get_db
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.driver import DriverProfileResponse, DriverVerificationUpdate
from app.schemas.vehicle import VehicleResponse, VehicleVerificationUpdate
from app.services.driver_identity_service import DriverIdentityService
from app.utils.dependencies import require_admin

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
)


@router.get("/drivers", response_model=list[DriverProfileResponse])
def list_drivers(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    drivers = (
        db.query(User)
        .filter(User.role == "driver")
        .order_by(User.created_at.desc())
        .all()
    )

    return [
        DriverIdentityService.profile_response(db, driver)
        for driver in drivers
    ]


@router.patch(
    "/drivers/{driver_id}/verification",
    response_model=DriverProfileResponse,
)
def update_driver_verification(
    driver_id: int,
    payload: DriverVerificationUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    status = payload.status.strip().lower()

    if status not in VerificationStatus.ALL:
        raise HTTPException(
            status_code=422,
            detail="Invalid verification status.",
        )

    driver = (
        db.query(User)
        .filter(User.id == driver_id, User.role == "driver")
        .first()
    )

    if driver is None:
        raise HTTPException(status_code=404, detail="Driver not found.")

    driver.verification_status = status
    db.commit()
    db.refresh(driver)

    return DriverIdentityService.profile_response(db, driver)


@router.get("/vehicles", response_model=list[VehicleResponse])
def list_vehicles(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    return (
        db.query(Vehicle)
        .order_by(Vehicle.created_at.desc())
        .all()
    )


@router.patch(
    "/vehicles/{vehicle_id}/verification",
    response_model=VehicleResponse,
)
def update_vehicle_verification(
    vehicle_id: int,
    payload: VehicleVerificationUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    status = payload.status.strip().lower()

    if status not in (
        VerificationStatus.PENDING,
        VerificationStatus.APPROVED,
        VerificationStatus.REJECTED,
    ):
        raise HTTPException(
            status_code=422,
            detail="Invalid vehicle verification status.",
        )

    vehicle = db.query(Vehicle).filter(
        Vehicle.id == vehicle_id
    ).first()

    if vehicle is None:
        raise HTTPException(
            status_code=404,
            detail="Vehicle not found.",
        )

    vehicle.verification_status = status
    db.commit()
    db.refresh(vehicle)

    return vehicle