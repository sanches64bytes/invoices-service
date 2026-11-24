from fastapi import FastAPI

from .v1 import v1_router

api = FastAPI()

api.include_router(v1_router, prefix="/v1")
