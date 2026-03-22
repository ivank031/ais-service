from datetime import datetime
from pydantic import BaseModel
from typing import Optional

class VesselPosition(BaseModel):
    mmsi: int
    imo: int
    ts: datetime
    latitude: float
    longitude: float
    sog: Optional[float] = None
    cog: Optional[float] = None
    heading: Optional[float] = None
    nav_status: Optional[int] = None
    rot: Optional[float] = None
    receiver_type: Optional[str] = None
    received_at: Optional[datetime] = None