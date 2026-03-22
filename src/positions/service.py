from __future__ import annotations

import httpx
import asyncio
from collections import defaultdict
from datetime import datetime, timezone, timedelta

from ais.client import AISClient
from .repository import PositionsRepo
from .schemas import VesselPosition

class PositionsService:
    def __init__(
        self,
        repo: PositionsRepo,
        ais: AISClient,
        ttl: timedelta,
        cooldown: timedelta,
    ) -> None:
        self._repo = repo
        self._ais = ais
        self._ttl = ttl
        self._cooldown = cooldown

        self._locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

    def _now(self) -> datetime:
        return datetime.now(timezone.utc)

    def _age(self, received_at: datetime) -> timedelta:
        # asyncpg may return naive datetimes depending on column type; treat as UTC if naive
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=timezone.utc)
        return self._now() - received_at

    async def add_position(self, position: VesselPosition) -> None:
        await self._repo.add_position(position)

    # async def list_positions(self, mmsi: int, limit: int = 500) -> list[VesselPosition]:
    #     return await self._repo.list_positions(mmsi=mmsi, limit=limit)

    # async def get_latest(self, mmsi: int) -> VesselPosition | None:
    #     return await self._repo.get_latest(mmsi=mmsi)

    async def get_latest(self, mmsi: int | None = None, imo: int | None = None, refresh: bool = False) -> VesselPosition | None:
        # 1. Require at least one identifier
        if not imo and not mmsi:
            raise ValueError("Either MMSI or IMO must be provided")

        # 2. Prefer IMO; if only MMSI, resolve to IMO
        imo = await self._resolve_to_imo(mmsi, imo)
        if imo is None:
            return None

        # 3. Use IMO everywhere internally
        cached = await self._repo.get_latest(imo=imo)

        # No cached -> try fetch immediately
        if cached is None or cached.received_at is None:
            return await self._refresh_latest_under_lock(imo=imo, cached=cached)

        age = self._age(cached.received_at)
        is_stale = age >= self._ttl
        should_refresh = refresh or is_stale
        can_refresh = age >= self._cooldown

        if not should_refresh or not can_refresh:
            return cached

        return await self._refresh_latest_under_lock(imo=imo, cached=cached)

    async def _resolve_imo_from_mmsi(self, mmsi: int) -> int | None:
        return await self._repo.get_imo_from_mmsi(mmsi=mmsi)
    
    async def _resolve_to_imo(self, mmsi: int | None, imo: int | None) -> int | None:
        if imo is not None:
            return imo
        if mmsi is not None:
            return await self._resolve_imo_from_mmsi(mmsi)
        return None


    async def _refresh_latest_under_lock(self,
        imo: int,
        cached: VesselPosition | None,
    ) -> VesselPosition | None:
        async with self._locks[imo]:
            # Re-check cache after acquiring lock
            cached2 = await self._repo.get_latest(imo=imo)
            if cached2 is not None and self._age(cached2.received_at) < self._cooldown:
                return cached2

            try:
                fresh = await self._ais.fetch_latest(imo=imo)
            except httpx.ReadTimeout:
    # fallback to cached data
                fresh = cached
            if fresh is None:
                return cached2 if cached2 is not None else cached

            await self._repo.add_position(fresh)  # writes history + latest
            return fresh

    async def list_positions(self, mmsi: int | None = None, imo : int | None = None, limit: int = 500, refresh: bool = False) -> list[VesselPosition]:
        imo = await self._resolve_to_imo(mmsi, imo)
        if imo is None:
            return [] 
        
        # Optional: refresh latest first, then return history
        if refresh:
            await self.get_latest(mmsi=mmsi, imo=imo, refresh=True)

        return await self._repo.list_positions(imo=imo, limit=limit)