from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.constants.ride_status import RideStatus
from app.models.lost_item_report import LostItemReport
from app.models.passenger import Passenger
from app.models.ride_request import RideRequest
from app.models.user import User


class LostItemService:
    @staticmethod
    def create_report(
        db: Session,
        current_user: User,
        ride_id: int,
        item_type: str,
        description: str,
    ):
        passenger = (
            db.query(Passenger)
            .filter(Passenger.user_id == current_user.id)
            .first()
        )

        if passenger is None:
            raise HTTPException(
                status_code=403,
                detail="Passenger profile not found.",
            )

        ride = (
            db.query(RideRequest)
            .filter(
                RideRequest.id == ride_id,
                RideRequest.passenger_id == passenger.id,
            )
            .first()
        )

        if ride is None:
            raise HTTPException(
                status_code=404,
                detail="Ride not found.",
            )

        if ride.status != RideStatus.COMPLETED:
            raise HTTPException(
                status_code=400,
                detail="Lost items can only be reported after a completed ride.",
            )

        if ride.accepted_driver_id is None:
            raise HTTPException(
                status_code=400,
                detail="This ride does not have an assigned driver.",
            )

        existing = (
            db.query(LostItemReport)
            .filter(
                LostItemReport.ride_id == ride.id,
                LostItemReport.passenger_id == passenger.id,
                LostItemReport.status.in_(
                    ["reported", "found"]
                ),
            )
            .first()
        )

        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail="A lost-item report already exists for this ride.",
            )

        report = LostItemReport(
            ride_id=ride.id,
            passenger_id=passenger.id,
            driver_id=ride.accepted_driver_id,
            item_type=item_type.strip(),
            description=description.strip(),
            status="reported",
            created_at=datetime.utcnow(),
        )

        db.add(report)
        db.commit()
        db.refresh(report)

        return report