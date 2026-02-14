from __future__ import annotations

from decimal import Decimal
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user_id
from app.api.schemas import PlaceBidRequest, BuyNowRequest, BidOut, BidResponse
from app.application.services.bidding_service import (
    handle_buy_now,
    handle_max_bid,
    handle_regular_bid,
)
from app.domain.entities.auction_models import AuctionItemBid
from app.infrastructure.messaging import get_publisher


router = APIRouter(prefix="/bids", tags=["bids"])


@router.get("/{auction_item_id}", response_model=List[BidOut])
def list_bids(auction_item_id: int, db: Session = Depends(get_db)):
    stmt = (
        select(AuctionItemBid)
        .where(AuctionItemBid.auction_item_id == auction_item_id)
        .order_by(AuctionItemBid.bid.desc(), AuctionItemBid.created_at.asc())
    )
    rows = list(db.execute(stmt).scalars())
    return [
        BidOut(
            auction_item_bid_id=b.auction_item_bid_id,
            created_at=b.created_at,
            auction_item_id=b.auction_item_id,
            bid=b.bid,
            bidder_id=b.bidder_id,
            bid_type=b.bid_type,
            reservation_price_reached=b.reservation_price_reached,
            bidder_country_code=b.bidder_country_code,
        )
        for b in rows
    ]


@router.post("", response_model=BidResponse)
def place_bid(
    payload: PlaceBidRequest,
    db: Session = Depends(get_db),
    user_id=Depends(get_current_user_id),
):
    publisher = get_publisher()
    if payload.type == "regular":
        body, code = handle_regular_bid(
            db=db,
            publisher=publisher,
            auction_item_id=payload.auction_item_id,
            user_id=user_id,
            incoming_bid=Decimal(str(payload.bid)),
        )
    else:
        body, code = handle_max_bid(
            db=db,
            publisher=publisher,
            auction_item_id=payload.auction_item_id,
            user_id=user_id,
            incoming_max_bid=Decimal(str(payload.bid)),
        )
    if code >= 400:
        raise HTTPException(status_code=code, detail=body.get("message", "Error"))
    # Commit transaction after service operations
    db.commit()
    return BidResponse(**body)


@router.post("/buy-now", response_model=BidResponse)
def buy_now(
    payload: BuyNowRequest,
    db: Session = Depends(get_db),
    user_id=Depends(get_current_user_id),
):
    publisher = get_publisher()
    body, code = handle_buy_now(
        db=db, publisher=publisher, auction_item_id=payload.auction_item_id, user_id=user_id
    )
    if code >= 400:
        raise HTTPException(status_code=code, detail=body.get("message", "Error"))
    db.commit()
    return BidResponse(**body)
