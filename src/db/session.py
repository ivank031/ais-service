import os
import ssl
import asyncpg
from fastapi import FastAPI, Request

def make_ssl_context() -> ssl.SSLContext:
    return ssl.create_default_context()

def get_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url

async def init_db(app: FastAPI) -> None:
    app.state.db = await asyncpg.create_pool(
        dsn=get_database_url(),
        min_size=1,
        max_size=10,         
        timeout=5.0,          
        command_timeout=10.0,
    )

async def close_db(app: FastAPI) -> None:
    pool = getattr(app.state, "db", None)
    if pool:
        await pool.close()

# def get_db_pool(request: Request) -> asyncpg.Pool:
#     return request.app.state.db

def get_db_pool(request: Request) -> asyncpg.Pool:
    pool = getattr(request.app.state, "db", None)
    if pool is None:
        raise RuntimeError("DB pool is not initialized")
    return pool
