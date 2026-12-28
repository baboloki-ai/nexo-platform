from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)

from app.database.base import Base


class Notification(Base):
    __tablename__ = "notifications"

    __table_args__ = (
        CheckConstraint(
            """
            (driver_id IS NOT NULL AND passenger_id IS NULL)
            OR
            (driver_id IS NULL AND passenger_id IS NOT NULL)
            """,
            name="ck_notifications_exactly_one_recipient",
        ),
        Index("ix_notifications_status_next_attempt", "status", "next_attempt_at"),
        Index("ix_notifications_driver_id", "driver_id"),
        Index("ix_notifications_passenger_id", "passenger_id"),
        Index("ix_notifications_created_at", "created_at"),
        Index("ix_notifications_driver_read_created", "driver_id", "is_read", "created_at"),
        Index("ix_notifications_passenger_read_created", "passenger_id", "is_read", "created_at"),
    )

    id = Column(Integer, primary_key=True, index=True)

    # Exactly one recipient must be specified.
    # Driver IDs reference users.id.
    # Passenger IDs reference passengers.id.
    driver_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
    )

    passenger_id = Column(
        Integer,
        ForeignKey("passengers.id", ondelete="CASCADE"),
        nullable=True,
    )

    event_type = Column(String(100), nullable=False)
    message = Column(Text, nullable=False)
    payload = Column(JSON, nullable=True)

    # Delivery tracking
    status = Column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    attempts = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    next_attempt_at = Column(DateTime, nullable=True)
    locked_until = Column(DateTime, nullable=True)
    claim_token = Column(String(36), nullable=True)
    last_error = Column(Text, nullable=True)

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    sent_at = Column(DateTime, nullable=True)

    # User read tracking
    is_read = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    read_at = Column(DateTime, nullable=True)