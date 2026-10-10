from datetime import datetime

from pydantic import BaseModel, Field


class LostItemReportCreate(BaseModel):
    ride_id: int
    item_type: str = Field(min_length=1, max_length=50)
    description: str = Field(min_length=1, max_length=1000)


class LostItemReportResponse(BaseModel):
    id: int
    ride_id: int
    passenger_id: int
    driver_id: int
    item_type: str
    description: str
    status: str
    created_at: datetime
    driver_responded_at: datetime | None = None
    resolved_at: datetime | None = None

    model_config = {"from_attributes": True}