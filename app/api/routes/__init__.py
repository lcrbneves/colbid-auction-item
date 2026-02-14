from __future__ import annotations

from fastapi import APIRouter

from .bids import router as bids_router


api_router = APIRouter()
api_router.include_router(bids_router)

__all__ = ["api_router"]
