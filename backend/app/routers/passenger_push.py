from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import config
from app.database.dependencies import get_db
from app.models.driver_push_subscription import DriverPushSubscription
from app.models.passenger_push_subscription import PassengerPushSubscription
from app.models.user import User
from app.schemas.push import (
    PassengerPushSubscriptionOut,
    PushSubscriptionDelete,
    PushSubscriptionIn,
    VapidPublicKeyOut,
)
from app.utils.dependencies import get_current_user

router = APIRouter(
    prefix="/passengers/push",
    tags=["Passenger Push"],
)


def _require_passenger(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "passenger":
        raise HTTPException(
            status_code=403,
            detail="Only passengers can access this resource.",
        )
    return current_user


@router.get("/vapid-public-key", response_model=VapidPublicKeyOut)
def get_vapid_public_key(
    _passenger: User = Depends(_require_passenger),
):
    if not config.VAPID_PUBLIC_KEY:
        raise HTTPException(
            status_code=503,
            detail="Push notifications are not configured.",
        )
    return VapidPublicKeyOut(vapid_public_key=config.VAPID_PUBLIC_KEY)


@router.post("/subscriptions", response_model=PassengerPushSubscriptionOut)
def register_push_subscription(
    payload: PushSubscriptionIn,
    db: Session = Depends(get_db),
    passenger: User = Depends(_require_passenger),
):
    endpoint = payload.endpoint.strip()
    p256dh = payload.keys.p256dh.strip()
    auth = payload.keys.auth.strip()
    if not endpoint or not p256dh or not auth:
        raise HTTPException(status_code=400, detail="Invalid push subscription.")

    # A browser endpoint belongs to the account currently registering it.
    # This prevents the same browser/device from remaining subscribed to a
    # previously signed-in driver account.
    db.query(DriverPushSubscription).filter(
        DriverPushSubscription.endpoint == endpoint
    ).delete(synchronize_session=False)

    now = datetime.utcnow()
    existing = (
        db.query(PassengerPushSubscription)
        .filter(PassengerPushSubscription.endpoint == endpoint)
        .first()
    )
    if existing is not None:
        existing.user_id = passenger.id
        existing.p256dh = p256dh
        existing.auth = auth
        existing.updated_at = now
        subscription = existing
    else:
        subscription = PassengerPushSubscription(
            user_id=passenger.id,
            endpoint=endpoint,
            p256dh=p256dh,
            auth=auth,
            created_at=now,
            updated_at=now,
        )
        db.add(subscription)

    db.commit()
    db.refresh(subscription)
    return PassengerPushSubscriptionOut(
        user_id=subscription.user_id,
        endpoint=subscription.endpoint,
    )


@router.delete("/subscriptions", response_model=PassengerPushSubscriptionOut)
def delete_push_subscription(
    payload: PushSubscriptionDelete,
    db: Session = Depends(get_db),
    passenger: User = Depends(_require_passenger),
):
    endpoint = payload.endpoint.strip()
    subscription = (
        db.query(PassengerPushSubscription)
        .filter(
            PassengerPushSubscription.endpoint == endpoint,
            PassengerPushSubscription.user_id == passenger.id,
        )
        .first()
    )
    if subscription is None:
        raise HTTPException(status_code=404, detail="Push subscription not found.")

    db.delete(subscription)
    db.commit()
    return PassengerPushSubscriptionOut(
        user_id=passenger.id,
        endpoint=endpoint,
    )
