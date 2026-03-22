from __future__ import annotations

from datetime import timezone

from ais.schemas import AISStreamMessage
from positions.schemas import VesselPosition


def aisstream_to_position(msg: AISStreamMessage) -> VesselPosition:
    meta = msg.MetaData
    report = msg.Message.Message

    ts = meta.time_utc
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    else:
        ts = ts.astimezone(timezone.utc)

    # Prefer report lat/lon if present, else metadata
    lat = getattr(report, "Latitude", None) or meta.latitude
    lon = getattr(report, "Longitude", None) or meta.longitude

    return VesselPosition(
        mmsi=meta.MMSI,
        ts=ts,
        latitude=lat,
        longitude=lon,
        sog=getattr(report, "Sog", None),
        cog=getattr(report, "Cog", None),
        heading=None,
        nav_status=None,
        rot=None,
        receiver_type="aisstream",
        received_at=None,  # DB COALESCE(now())
    )
