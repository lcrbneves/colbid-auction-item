from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base


class AuctionItem(Base):
    __tablename__ = "auction_item"
    __table_args__ = {"schema": "auction"}

    auction_item_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    seller_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True))

    # dynamic state fields used by bidding logic
    current_highest_bid: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    current_highest_bidder: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    next_minimum_bid: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    value_min_increment: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    bids_counter: Mapped[int] = mapped_column(Integer, default=0)

    # auction config
    reservation_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    auto_extension: Mapped[bool] = mapped_column(Boolean, default=False)
    end_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    buy_now_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)

    # settlement
    final_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)


class AuctionItemBidIncrement(Base):
    __tablename__ = "auction_item_bid_increment"
    __table_args__ = (
        CheckConstraint("(max_amount IS NULL) OR (min_amount <= max_amount)", name="chk_bid_increment_range"),
        {"schema": "auction"},
    )

    bid_increment_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    min_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    max_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    increment_value: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)


class AuctionItemBid(Base):
    __tablename__ = "auction_item_bid"
    __table_args__ = {"schema": "auction"}

    auction_item_bid_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    auction_item_id: Mapped[int] = mapped_column(ForeignKey("auction.auction_item.auction_item_id", ondelete="CASCADE"))
    bid: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    bidder_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    bid_type: Mapped[str] = mapped_column(String(10), nullable=False)
    reservation_price_reached: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    bidder_country_code: Mapped[Optional[str]] = mapped_column(String(2), nullable=True)


class AuctionItemMaxBid(Base):
    __tablename__ = "auction_item_max_bid"
    __table_args__ = (
        {"schema": "auction"},
    )

    auction_item_max_bid_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    auction_item_id: Mapped[int] = mapped_column(ForeignKey("auction.auction_item.auction_item_id", ondelete="CASCADE"))
    bidder_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    max_bid: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    bid_type: Mapped[str] = mapped_column(String(10), nullable=False)
    reservation_price_reached: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
