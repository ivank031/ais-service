from __future__ import annotations

from typing import Protocol
import asyncpg

from .schemas import VesselPosition

class PositionsRepo(Protocol):
    async def get_latest(self, imo: int) -> VesselPosition | None: ...
    async def add_position(self, position: VesselPosition) -> None: ...
    async def list_positions(self, imo: int, limit: int = 500) -> list[VesselPosition]: ...
    async def get_imo_from_mmsi(self, mmsi: int) -> int | None: ...

class InMemoryPositionsRepo:
    def __init__(self) -> None:
        self._items: list[VesselPosition] = []

    async def add_position(self, position: VesselPosition) -> None:
        self._items.append(position)

    async def get_latest(self, imo: int) -> VesselPosition | None:
        items = [p for p in self._items if p.imo == imo]
        if not items:
            return None
        return max(items, key=lambda p: p.ts)
    
    # async def list_positions(self) -> list[VesselPosition]:
    #     return list(self._items)

    async def list_positions(self, imo: int, limit: int = 500) -> list[VesselPosition]:
        items = [p for p in self._items if p.imo == imo]
        items.sort(key=lambda p: p.ts, reverse=True)
        return items[:limit]

    async def get_imo_from_mmsi(self, mmsi: int) -> int | None:
        for p in self._items:
            if p.mmsi == mmsi:
                return p.imo
        return None

class PostgresPositionsRepo:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def _get_ship_id(self, conn: asyncpg.Connection, imo: int) -> str | None:
        row = await conn.fetchrow("SELECT ship_id FROM vessels WHERE imo = $1", imo)
        return row["ship_id"] if row else None
    
    async def _require_ship_id(self, conn: asyncpg.Connection, imo: int) -> str:
        ship_id = await self._get_ship_id(conn, imo)
        if ship_id is None:
            # Option 1: fail fast
            raise ValueError(f"Unknown vessel IMO={imo}")
            # Option 2: auto-create vessel row (uncomment if you want)
            # ship_id = await conn.fetchval(
            #   "INSERT INTO vessels (mmsi) VALUES ($1) RETURNING ship_id", position.mmsi
            # )
        return ship_id

    
    async def add_position(self, position: VesselPosition) -> None:
        insert_history = """
        INSERT INTO vessel_positions
            (ship_id, ts, received_at, lat, lon, sog, cog, heading, nav_status, rot, receiver_type)
        VALUES
            ($1, $2, COALESCE($3, now()), $4, $5, $6, $7, $8, $9, $10, $11)
        """
        upsert_latest = """
        INSERT INTO vessel_positions_latest
            (ship_id, ts, received_at, lat, lon, sog, cog, heading, nav_status, rot, receiver_type)
        VALUES
            ($1, $2, COALESCE($3, now()), $4, $5, $6, $7, $8, $9, $10, $11)
        ON CONFLICT (ship_id) DO UPDATE SET
            ts = EXCLUDED.ts,
            received_at = EXCLUDED.received_at,
            lat = EXCLUDED.lat,
            lon = EXCLUDED.lon,
            sog = EXCLUDED.sog,
            cog = EXCLUDED.cog,
            heading = EXCLUDED.heading,
            nav_status = EXCLUDED.nav_status,
            rot = EXCLUDED.rot,
            receiver_type = EXCLUDED.receiver_type
        WHERE vessel_positions_latest.ts IS NULL OR EXCLUDED.ts > vessel_positions_latest.ts
        """

        async with self._pool.acquire() as conn:
            async with conn.transaction():
                # ship_id = await self._get_ship_id(conn, position.mmsi)
                ship_id = await self._require_ship_id(conn, position.imo)
                await conn.execute(
                    insert_history,
                    ship_id,
                    position.ts,
                    position.received_at,
                    position.latitude,
                    position.longitude,
                    position.sog,
                    position.cog,
                    position.heading,
                    position.nav_status,
                    position.rot,
                    position.receiver_type,
                )

                await conn.execute(
                    upsert_latest,
                    ship_id,
                    position.ts,
                    position.received_at,
                    position.latitude,
                    position.longitude,
                    position.sog,
                    position.cog,
                    position.heading,
                    position.nav_status,
                    position.rot,
                    position.receiver_type,
                )

    async def list_positions(self, imo: int, limit: int = 500) -> list[VesselPosition]:
        query = """
         SELECT vp.ts, vp.lat, vp.lon, vp.sog, vp.cog, vp.heading,
            vp.nav_status, vp.rot, vp.receiver_type, vp.received_at,
            v.mmsi
        FROM vessel_positions vp
        JOIN vessels v ON v.ship_id = vp.ship_id
        WHERE v.imo = $1
        ORDER BY vp.ts DESC
        LIMIT $2
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(query, imo, limit)

        return [
            VesselPosition(
                mmsi=r["mmsi"],
                imo=imo,
                ts=r["ts"],
                latitude=r["lat"],
                longitude=r["lon"],
                sog=r["sog"],
                cog=r["cog"],
                heading=r["heading"],
                nav_status=r["nav_status"],
                rot=r["rot"],
                receiver_type=r["receiver_type"],
                received_at=r["received_at"],
            )
            for r in rows
        ]

    async def get_latest(self, imo: int) -> VesselPosition | None:
        query = """
        SELECT vp.ts, vp.lat, vp.lon, vp.sog, vp.cog, vp.heading,
            vp.nav_status, vp.rot, vp.receiver_type, vp.received_at,
            v.mmsi
        FROM vessel_positions vp
        JOIN vessels v ON v.ship_id = vp.ship_id
        WHERE v.imo = $1
        ORDER BY vp.ts DESC
        LIMIT 1
        """
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, imo)

        if row is None:
            return None

        return VesselPosition(
            mmsi=row["mmsi"],
            imo=imo,
            ts=row["ts"],
            latitude=row["lat"],
            longitude=row["lon"],
            sog=row["sog"],
            cog=row["cog"],
            heading=row["heading"],
            nav_status=row["nav_status"],
            rot=row["rot"],
            receiver_type=row["receiver_type"],
            received_at=row["received_at"],
        )
    

    async def get_imo_from_mmsi(self, mmsi: int) -> int | None:
        row = await self._pool.fetchrow("SELECT imo FROM vessels WHERE mmsi = $1", mmsi)
        return row["imo"]
