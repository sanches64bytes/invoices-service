from fastapi import APIRouter

from .nfce import router as nfce_router

v1_router = APIRouter()
v1_router.include_router(nfce_router)
