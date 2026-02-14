from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class PlaceBidRequest(BaseModel):
    auction_item_id: int
    bid: Decimal = Field(..., gt=0)
    type: Literal["regular", "max"]


class BuyNowRequest(BaseModel):
    auction_item_id: int


class BidOut(BaseModel):
    auction_item_bid_id: int
    created_at: datetime
    auction_item_id: int
    bid: Decimal
    bidder_id: UUID
    bid_type: str
    reservation_price_reached: bool
    bidder_country_code: Optional[str] = None


class BidResponse(BaseModel):
    message: str
    max_bid_id: Optional[int] = None
    bid_id: Optional[int] = None
    highest_bidder: bool
    next_minimum_bid: Decimal
