from dotenv import load_dotenv
load_dotenv()

import uvicorn
import time
from fastapi import FastAPI, Request
from db.session import init_db, close_db
from positions.router import router as positions_router


def create_app() -> FastAPI:
    app = FastAPI()

    @app.middleware("http")
    async def log_start(request: Request, call_next):
        print(f"--> {request.method} {request.url.path}?{request.url.query}")
        t0 = time.time()
        try:
            response = await call_next(request)
            return response
        finally:
            dt = (time.time() - t0) * 1000
            print(f"<-- {request.method} {request.url.path} {dt:.1f}ms")


    app.include_router(positions_router)

    @app.on_event("startup")
    async def startup():
        await init_db(app)

    @app.on_event("shutdown")
    async def shutdown():
        await close_db(app)

    return app


app = create_app()

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
