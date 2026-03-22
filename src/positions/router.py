import os
import asyncpg
from fastapi import APIRouter, Depends, Query, HTTPException
from datetime import timedelta
from ais.client import AISClient

from .schemas import VesselPosition
from .service import PositionsService
from db.session import get_db_pool
from .repository import (
    PositionsRepo,
    InMemoryPositionsRepo,
    PostgresPositionsRepo,
)

router = APIRouter(prefix="/positions", tags=["positions"])

_memory_repo = InMemoryPositionsRepo()
_ais_client: AISClient | None = None

def get_ais_client() -> AISClient:
    global _ais_client
    if _ais_client is None:
        _ais_client = AISClient(
            # base_url=os.environ["AIS_BASE_URL"],
            # api_key=os.environ["AIS_API_KEY"],
            base_url=os.environ["MARINESIA_URL"],
            api_key=os.environ["MARINESIA_KEY"],
        )
    return _ais_client

def get_positions_repo(
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> PositionsRepo:
    backend = os.getenv("POSITIONS_BACKEND", "memory").lower()
    if backend == "memory":
        return _memory_repo
    if backend == "postgres":
        return PostgresPositionsRepo(pool)
    raise RuntimeError(f"Unknown POSITIONS_BACKEND={backend!r}")

# def get_service(repo: PositionsRepo = Depends(get_positions_repo)) -> PositionsService:
#     return PositionsService(repo)


def get_service(repo: PositionsRepo = Depends(get_positions_repo)) -> PositionsService:
    # ttl_s = int(os.getenv("POSITIONS_TTL_SECONDS", "3600"))
    # cooldown_s = int(os.getenv("POSITIONS_COOLDOWN_SECONDS", "120"))
    ttl_s = int(os.environ["POSITIONS_TTL_SECONDS"])
    cooldown_s = int(os.environ["POSITIONS_COOLDOWN_SECONDS"])

    return PositionsService(
        repo=repo,
        ais=get_ais_client(),
        ttl=timedelta(seconds=ttl_s),
        cooldown=timedelta(seconds=cooldown_s),
    )

@router.post("")
async def add_position(
    position: VesselPosition,
    service: PositionsService = Depends(get_service),
):
    await service.add_position(position)
    return {"status": "ok"}

@router.get("")
async def list_positions(
    mmsi: int | None = Query(None, description="MMSI of the vessel"),
    imo: int | None = Query(None, description="IMO of the vessel"),
    limit: int = Query(500, ge=1, le=5000),
    refresh: bool = Query(False),
    service: PositionsService = Depends(get_service),
) -> list[VesselPosition]:
    if not imo and not mmsi:
        raise HTTPException(status_code=400, detail="Either MMSI or IMO must be provided")

    return await service.list_positions(mmsi=mmsi, imo=imo, limit=limit, refresh=refresh)

@router.get("/latest")
async def get_latest(
    mmsi: int | None = Query(None, description="MMSI of the vessel"),
    imo: int | None = Query(None, description="IMO of the vessel"),
    refresh: bool = Query(False, description="Force refresh from AIS API"),
    service: PositionsService = Depends(get_service),
) -> VesselPosition | None:
    # Require at least one identifier
    if not imo and not mmsi:
        raise HTTPException(status_code=400, detail="Either MMSI or IMO must be provided")
    
    # Call service layer with either MMSI or IMO
    return await service.get_latest(mmsi=mmsi, imo=imo, refresh=refresh)

# @router.get("/{mmsi}")
# async def list_positions(
#     mmsi: int,
#     limit: int = Query(500, ge=1, le=5000),
#     refresh: bool = Query(False),
#     service: PositionsService = Depends(get_service),
# ) -> list[VesselPosition]:
#     return await service.list_positions(mmsi=mmsi, limit=limit, refresh=refresh)

# @router.get("/{mmsi}/latest")
# async def get_latest(
#     mmsi: int,
#     refresh: bool = Query(False),
#     service: PositionsService = Depends(get_service),
# ) -> VesselPosition | None:
#     return await service.get_latest(mmsi=mmsi, refresh=refresh)