from datetime import datetime
from pydantic import BaseModel, field_validator

class AISPositionReport(BaseModel):
    Cog: int
    Latitude: float
    Longitude: float
    Sog: int

class AISMessage(BaseModel):
    Message: AISPositionReport

class AISStreamMetaData(BaseModel):
    MMSI: int
    ShipName: str | None = None
    latitude: float
    longitude: float
    time_utc: datetime

    @field_validator("time_utc", mode="before")
    @classmethod
    def parse_ais_time(cls, v):
        if isinstance(v, datetime):
            return v
        if isinstance(v, str):
            s = v.strip()
            # Common " ... UTC"
            if s.endswith(" UTC"):
                s = s[:-4] + " +0000"
                return datetime.strptime(s, "%Y-%m-%d %H:%M:%S.%f %z")
            # ISO-8601 (best effort)
            try:
                dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
                return dt
            except ValueError:
                pass
            # Fallback if it’s already "+0000" style
            return datetime.strptime(s, "%Y-%m-%d %H:%M:%S.%f %z")
        raise TypeError("Invalid time_utc")


    # @field_validator("time_utc", mode="before")
    # @classmethod
    # def parse_ais_time(cls, v):
    #     if isinstance(v, str) and v.endswith(" UTC"):
    #         v = v.replace(" UTC", "")
    #     return datetime.strptime(v, "%Y-%m-%d %H:%M:%S.%f %z")

class AISStreamMessage(BaseModel):
    Message: AISMessage
    MessageType: str
    MetaData: AISStreamMetaData

