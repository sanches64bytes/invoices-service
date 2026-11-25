from fastapi import FastAPI

from utils.project import get_version

from .health import router as health_router
from .v1 import v1_router

api = FastAPI(version=get_version())

api.include_router(health_router)
api.include_router(v1_router, prefix="/v1")
