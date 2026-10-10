from sqlalchemy.orm import Session

from app.models.ride_request import RideRequest
from app.models.user import User
from app.services.marketplace_service import MarketplaceService
from app.services.notification_service import NotificationService


class DispatchService:
    """
    L3.0 marketplace broadcast.

    Does not claim a driver, reserve availability, or auto-assign
    nearest/cheapest. Pickup distance is decision-support only.
    """

    @staticmethod
    def _terminalize_no_driver_available(
        db: Session,
        ride: RideRequest,
    ) -> RideRequest:
        """
        Retained for Phase 3 tests that call it directly.
        Marketplace create/broadcast does not terminalize an open request.
        """
        from sqlalchemy import update

        from app.constants.ride_status import RideStatus

        result = db.execute(
            update(RideRequest)
            .where(
                RideRequest.id == ride.id,
                RideRequest.status == RideStatus.PENDING,
                RideRequest.accepted_driver_id.is_(None),
            )
            .values(status=RideStatus.NO_DRIVER_AVAILABLE)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            db.refresh(ride)
            return ride

        db.commit()
        db.refresh(ride)
        NotificationService.notify_no_driver_available(
            passenger_id=ride.passenger_id,
            ride_id=ride.id,
        )
        return ride

    @staticmethod
    def assign_driver(
        db: Session,
        ride: RideRequest,
    ) -> RideRequest:
        """
        Send a private ride offer to the nearest eligible driver.

        The driver is reserved while the offer is pending.
        If no eligible driver is available, the ride is terminalized.
        """
        from datetime import datetime

        from sqlalchemy import update

        from app.constants.ride_offer_status import RideOfferStatus
        from app.constants.ride_status import RideStatus
        from app.models.ride_offer import RideOffer

        if ride.status != RideStatus.PENDING:
            return ride

        drivers = MarketplaceService.eligible_drivers(db)

        candidates = []
        for driver in drivers:
            distance_km, eta_seconds = (
                MarketplaceService._pickup_decision_support(ride, driver)
            )
            if distance_km is not None:
                candidates.append(
                    (distance_km, eta_seconds, driver)
                )

        candidates.sort(key=lambda item: item[0])

        for _, _, driver in candidates:
            reservation = db.execute(
                update(User)
                .where(
                    User.id == driver.id,
                    User.availability_status == "available",
                )
                .values(availability_status="reserved")
                .execution_options(synchronize_session=False)
            )

            if reservation.rowcount != 1:
                continue

            now = datetime.utcnow()

            offer = RideOffer(
                ride_id=ride.id,
                driver_id=driver.id,
                status=RideOfferStatus.PENDING,
                offered_at=now,
            )
            db.add(offer)

            ride_result = db.execute(
                update(RideRequest)
                .where(
                    RideRequest.id == ride.id,
                    RideRequest.status == RideStatus.PENDING,
                    RideRequest.accepted_driver_id.is_(None),
                )
                .values(
                    status=RideStatus.PENDING_DRIVER_ACCEPTANCE,
                    accepted_driver_id=driver.id,
                )
                .execution_options(synchronize_session=False)
            )

            if ride_result.rowcount != 1:
                db.rollback()
                continue

            db.commit()
            db.refresh(ride)

            NotificationService.send_ride_offer(
                driver_id=driver.id,
                ride_id=ride.id,
                pickup=ride.pickup_location,
                destination=ride.destination,
                fare=float(
                    ride.passenger_current_offer
                    or ride.proposed_fare
                ),
            )

            return ride

        return DispatchService._terminalize_no_driver_available(
            db=db,
            ride=ride,
        )

    @staticmethod
    def broadcast_marketplace_request(
        db: Session,
        ride: RideRequest,
    ) -> RideRequest:
        return MarketplaceService.broadcast_marketplace_request(db=db, ride=ride)
