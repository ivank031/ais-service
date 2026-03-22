from __future__ import annotations

import httpx
from typing import Optional
from datetime import datetime, timezone

from ais.schemas import AISStreamMessage
from ais.mappers import aisstream_to_position
from positions.schemas import VesselPosition

class AISClient:
    def __init__(self, base_url: str, api_key: str) -> None:
        self._api_key = api_key
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=10.0,
        )

    async def fetch_latest(self, mmsi: Optional[int] = None, imo: Optional[int] = None, age: int = 10) -> Optional[VesselPosition]:
        """
        Fetch the latest AIS position for a vessel from GoRadar.
        - If both IMO and MMSI are provided, IMO is preferred.
        - age: maximum age of positions in minutes (default 10).
        """
        if not mmsi and not imo:
            raise ValueError("Either MMSI or IMO must be provided")

        params = {"key": self._api_key, "age": int(age)}
        if imo:
            params["imo"] = str(imo)
        elif mmsi:
            params["mmsi"] = str(mmsi)

        r = await self._client.get(
            "/g/list",
            params=params,
            headers={"accept": "application/json"},
        )

        if r.status_code == 404:
            return None

        r.raise_for_status()
        body = r.json()

        # Validate response structure
        if not isinstance(body, list) or not body:
            return None

        status_obj = body[0] or {}
        if status_obj.get("status") != "ok":
            return None

        # Find the first AIS object (you said you need just that one)
        ais_objects = [item.get("AIS") for item in body[1:] if "AIS" in item]
        if not ais_objects:
            return None

        data = ais_objects[0]

        ts_raw = data.get("TIMESTAMP")
        lat = data.get("LATITUDE")
        lng = data.get("LONGITUDE")
        sog = data.get("SPEED")
        cog = data.get("COURSE")

        if lat is None or lng is None or ts_raw is None:
            return None

        # Parse timestamp
        try:
            ts = datetime.strptime(ts_raw.replace(" UTC", ""), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except Exception:
            ts = datetime.now(timezone.utc)

        return VesselPosition(
            mmsi=int(data.get("MMSI", mmsi)),
            imo=int(data.get("IMO", imo)),
            ts=ts,
            latitude=float(lat),
            longitude=float(lng),
            sog=float(sog) if sog is not None else None,
            cog=float(cog) if cog is not None else None,
            heading=float(data.get("HEADING")) if data.get("HEADING") is not None else None,
            nav_status=int(data.get("STATUS")) if data.get("STATUS") is not None else None,
            rot=None,
            receiver_type="goradar",
            received_at=datetime.now(timezone.utc),
        )
