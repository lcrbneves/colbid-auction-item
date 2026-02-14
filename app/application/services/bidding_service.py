from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities.auction_models import (
    AuctionItem,
    AuctionItemBid,
    AuctionItemBidIncrement,
    AuctionItemMaxBid,
)
from app.infrastructure.messaging import MessagePublisher


@lru_cache(maxsize=1)
def _get_bid_increments_cached(session_memo_key: str) -> list[AuctionItemBidIncrement]:
    # lru_cache key is a dummy to allow manual invalidation if needed
    # Actual data is loaded per call site using a new DB session
    return []


def get_bid_increments(db: Session) -> list[AuctionItemBidIncrement]:
    return list(db.execute(select(AuctionItemBidIncrement).order_by(AuctionItemBidIncrement.min_amount)).scalars())


def get_min_increment(db: Session, bid_amount: Decimal) -> Decimal:
    increments = get_bid_increments(db)
    if not increments:
        raise ValueError("No bid increments configured")
    for inc in increments:
        if inc.min_amount <= bid_amount and (inc.max_amount is None or bid_amount <= inc.max_amount):
            return Decimal(str(inc.increment_value))
    max_inc = increments[-1]
    if bid_amount > max_inc.min_amount:
        return Decimal(str(max_inc.increment_value))
    raise ValueError(f"No valid increment found for bid amount: {bid_amount}")


def get_auction_item(db: Session, auction_item_id: int) -> Optional[AuctionItem]:
    return db.get(AuctionItem, auction_item_id)


def get_current_max_bid(db: Session, auction_item_id: int) -> Optional[AuctionItemMaxBid]:
    stmt = (
        select(AuctionItemMaxBid)
        .where(AuctionItemMaxBid.auction_item_id == auction_item_id)
        .order_by(AuctionItemMaxBid.created_at.desc())
        .limit(1)
    )
    return db.execute(stmt).scalars().first()


def get_current_highest_bid(db: Session, auction_item_id: int) -> Optional[AuctionItemBid]:
    stmt = (
        select(AuctionItemBid)
        .where(AuctionItemBid.auction_item_id == auction_item_id)
        .order_by(AuctionItemBid.bid.desc(), AuctionItemBid.created_at.asc())
        .limit(1)
    )
    return db.execute(stmt).scalars().first()


def _update_auction_item(
    auction_item: AuctionItem,
    highest_bid: Decimal,
    increment: Decimal,
    highest_bidder: UUID,
    nr_bids: int = 1,
) -> None:
    auction_item.current_highest_bid = highest_bid
    auction_item.current_highest_bidder = highest_bidder
    auction_item.next_minimum_bid = highest_bid + increment
    auction_item.value_min_increment = increment
    auction_item.updated_at = datetime.now(timezone.utc)
    auction_item.bids_counter = (auction_item.bids_counter or 0) + nr_bids

    # Auto-extension: extend by 2 minutes if <= 60s remain
    if auction_item.auto_extension and auction_item.end_date:
        now_utc = datetime.now(timezone.utc)
        if (auction_item.end_date - now_utc).total_seconds() <= 60:
            auction_item.end_date = auction_item.end_date + timedelta(seconds=120)


def handle_regular_bid(
    db: Session,
    publisher: MessagePublisher,
    auction_item_id: int,
    user_id: UUID,
    incoming_bid: Decimal,
) -> tuple[dict, int]:
    auction_item = get_auction_item(db, auction_item_id)
    if not auction_item:
        return {"message": "Auction item not found"}, 404

    if auction_item.seller_id == user_id:
        return {"message": "You cannot bid on your own auction"}, 400
    if auction_item.status != "active":
        return {"message": "Auction item is not active"}, 400

    next_minimum_bid = auction_item.next_minimum_bid or Decimal("0.00")
    if incoming_bid < next_minimum_bid:
        return {"message": f"Bid must be at least {next_minimum_bid:.2f}"}, 400

    new_bid = AuctionItemBid(
        auction_item_id=auction_item_id,
        bid=incoming_bid,
        bidder_id=user_id,
        bid_type="regular",
        created_at=datetime.now(timezone.utc),
        reservation_price_reached=False,
    )
    db.add(new_bid)

    increment = get_min_increment(db, incoming_bid)
    _update_auction_item(auction_item, incoming_bid, increment, user_id)
    db.flush()

    # Publish state update
    try:
        publisher.publish(
            f"auction_item.{auction_item_id}",
            {"action": "update", "object": {"auction_item_id": auction_item_id}},
        )
    except Exception:
        pass

    return {
        "message": "Regular bid placed successfully",
        "max_bid_id": None,
        "bid_id": new_bid.auction_item_bid_id,
        "highest_bidder": True,
        "next_minimum_bid": auction_item.next_minimum_bid or Decimal("0.00"),
    }, 200


def handle_max_bid(
    db: Session,
    publisher: MessagePublisher,
    auction_item_id: int,
    user_id: UUID,
    incoming_max_bid: Decimal,
) -> tuple[dict, int]:
    auction_item = get_auction_item(db, auction_item_id)
    if not auction_item:
        return {"message": "Auction item not found"}, 404
    if auction_item.seller_id == user_id:
        return {"message": "You cannot bid on your own auction"}, 400
    if auction_item.status != "active":
        return {"message": "Auction item is not active"}, 400

    current_max = get_current_max_bid(db, auction_item_id)
    if current_max and current_max.max_bid >= incoming_max_bid:
        return {"message": "Incoming max bid must be higher than current max bid"}, 400

    new_max = AuctionItemMaxBid(
        auction_item_id=auction_item_id,
        bidder_id=user_id,
        max_bid=incoming_max_bid,
        bid_type="max",
        created_at=datetime.now(timezone.utc),
        reservation_price_reached=False,
    )
    db.add(new_max)
    db.flush()

    try:
        publisher.publish(
            f"auction_item.{auction_item_id}",
            {"action": "update", "object": {"auction_item_id": auction_item_id}},
        )
    except Exception:
        pass

    return {
        "message": "Max bid placed successfully",
        "max_bid_id": new_max.auction_item_max_bid_id,
        "bid_id": None,
        "highest_bidder": True,
        "next_minimum_bid": auction_item.next_minimum_bid or Decimal("0.00"),
    }, 200


def handle_buy_now(
    db: Session,
    publisher: MessagePublisher,
    auction_item_id: int,
    user_id: UUID,
) -> tuple[dict, int]:
    auction_item = get_auction_item(db, auction_item_id)
    if not auction_item:
        return {"message": "Auction item not found"}, 404
    if not auction_item.buy_now_price:
        return {"message": "Buy Now not available"}, 400
    if auction_item.seller_id == user_id:
        return {"message": "Cannot buy your own item"}, 400
    if auction_item.status != "active":
        return {"message": "Auction item not active"}, 400

    buy_now_price = Decimal(str(auction_item.buy_now_price))
    current_highest = get_current_highest_bid(db, auction_item_id)
    if current_highest and current_highest.bid >= buy_now_price:
        return {"message": "Current bid already meets or exceeds Buy Now price"}, 400

    buy_now_bid = AuctionItemBid(
        auction_item_id=auction_item_id,
        bid=buy_now_price,
        bidder_id=user_id,
        bid_type="buy_now",
        created_at=datetime.now(timezone.utc),
        reservation_price_reached=True,
    )
    db.add(buy_now_bid)

    auction_item.status = "sold"
    auction_item.current_highest_bid = buy_now_price
    auction_item.current_highest_bidder = user_id
    auction_item.final_price = buy_now_price
    auction_item.bids_counter = (auction_item.bids_counter or 0) + 1
    auction_item.updated_at = datetime.now(timezone.utc)

    db.flush()

    try:
        publisher.publish(
            f"auction_item.{auction_item_id}",
            {"action": "update", "object": {"auction_item_id": auction_item_id}},
        )
        publisher.publish("sold.item", {"auction_item_id": auction_item_id})
    except Exception:
        pass

    return {
        "message": "Item bought successfully",
        "max_bid_id": None,
        "bid_id": buy_now_bid.auction_item_bid_id,
        "highest_bidder": True,
        "next_minimum_bid": buy_now_price,
    }, 200
