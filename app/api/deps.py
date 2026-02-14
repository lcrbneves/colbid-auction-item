from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Header, HTTPException, status
from sqlalchemy.orm import Session

from app.infrastructure.database import get_db


# get_db is imported from infrastructure.database to be used with Depends


def get_current_user_id(
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> UUID:
    """
    Simple authentication dependency.

    Note: In production, this should validate a JWT (via external Auth Service) and extract the
    subject (user id). For minimal integration and local testing, we accept an `X-User-Id` header
    containing a UUID string.
    """
    if not x_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-User-Id header",
        )
    try:
        return UUID(x_user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid X-User-Id header; must be UUID")
