from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class NotificationPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    message: str
    payload: Any | None = None
    status: str
    attempts: int
    created_at: datetime
    sent_at: datetime | None = None
    is_read: bool
    read_at: datetime | None = None


class NotificationListResponse(BaseModel):
    items: list[NotificationPublic]
    total: int
    limit: int
    offset: int


class NotificationUnreadCountResponse(BaseModel):
    unread_count: int


class NotificationReadResponse(BaseModel):
    message: str
    updated_count: int = 1