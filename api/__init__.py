from fastapi import FastAPI

from .health import router as health_router
from .v1 import v1_router

api = FastAPI()

api.include_router(health_router)
api.include_router(v1_router, prefix="/v1")
