from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database.base import Base


class LostItemReport(Base):
    __tablename__ = "lost_item_reports"

    __table_args__ = (
        Index("ix_lost_item_reports_ride_id", "ride_id"),
        Index("ix_lost_item_reports_passenger_id", "passenger_id"),
        Index("ix_lost_item_reports_driver_id", "driver_id"),
        Index("ix_lost_item_reports_status", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)

    ride_id = Column(
        Integer,
        ForeignKey("ride_requests.id", ondelete="CASCADE"),
        nullable=False,
    )

    passenger_id = Column(
        Integer,
        ForeignKey("passengers.id"),
        nullable=False,
    )

    driver_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )

    item_type = Column(String, nullable=False)
    description = Column(Text, nullable=False)

    status = Column(
        String,
        nullable=False,
        default="reported",
        server_default="reported",
    )

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    driver_responded_at = Column(
        DateTime,
        nullable=True,
    )

    resolved_at = Column(
        DateTime,
        nullable=True,
    )

    ride = relationship("RideRequest")
    passenger = relationship("Passenger")
    driver = relationship("User")