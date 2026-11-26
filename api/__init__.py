from contextlib import asynccontextmanager

from fastapi import FastAPI

from persistence import init_db
from utils.project import get_version

from .health import router as health_router
from .v1 import v1_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


api = FastAPI(version=get_version(), lifespan=lifespan)

api.include_router(health_router)
api.include_router(v1_router, prefix="/v1")
