from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.dependencies import get_db
from app.models.notification import Notification
from app.models.passenger import Passenger
from app.schemas.notification import (
    NotificationListResponse,
    NotificationReadResponse,
    NotificationUnreadCountResponse,
    NotificationPublic,
)
from app.utils.dependencies import get_current_user


router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
)


def _recipient_filter(db: Session, current_user):
    """Restrict notifications to the authenticated user's own account."""

    if current_user.role == "driver":
        return Notification.driver_id == current_user.id

    if current_user.role == "passenger":
        passenger_ids = [
            row[0]
            for row in db.query(Passenger.id)
            .filter(Passenger.user_id == current_user.id)
            .all()
        ]

        return Notification.passenger_id.in_(passenger_ids)

    raise HTTPException(
        status_code=403,
        detail="You are not authorised to access notifications.",
    )


@router.get("", response_model=NotificationListResponse)
def list_notifications(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    recipient_filter = _recipient_filter(db, current_user)

    query = db.query(Notification).filter(recipient_filter)

    total = query.count()

    notifications = (
        query
        .order_by(
            Notification.created_at.desc(),
            Notification.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )

    return NotificationListResponse(
        items=notifications,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/unread-count",
    response_model=NotificationUnreadCountResponse,
)
def get_unread_count(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    recipient_filter = _recipient_filter(db, current_user)

    unread_count = (
        db.query(Notification)
        .filter(
            recipient_filter,
            Notification.is_read.is_(False),
        )
        .count()
    )

    return NotificationUnreadCountResponse(
        unread_count=unread_count,
    )


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationReadResponse,
)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    recipient_filter = _recipient_filter(db, current_user)

    notification = (
        db.query(Notification)
        .filter(
            Notification.id == notification_id,
            recipient_filter,
        )
        .first()
    )

    if notification is None:
        raise HTTPException(
            status_code=404,
            detail="Notification not found.",
        )

    if notification.is_read:
        return NotificationReadResponse(
            message="Notification was already marked as read.",
            updated_count=0,
        )

    notification.is_read = True
    notification.read_at = datetime.utcnow()

    db.commit()

    return NotificationReadResponse(
        message="Notification marked as read.",
        updated_count=1,
    )


@router.patch(
    "/read-all",
    response_model=NotificationReadResponse,
)
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    recipient_filter = _recipient_filter(db, current_user)

    updated_count = (
        db.query(Notification)
        .filter(
            recipient_filter,
            Notification.is_read.is_(False),
        )
        .update(
            {
                Notification.is_read: True,
                Notification.read_at: datetime.utcnow(),
            },
            synchronize_session=False,
        )
    )

    db.commit()

    return NotificationReadResponse(
        message="Unread notifications marked as read.",
        updated_count=updated_count,
    )