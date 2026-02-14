from __future__ import annotations

from fastapi import FastAPI

from app.api.routes import api_router


def create_app() -> FastAPI:
    app = FastAPI(title="colbid-auction-bid")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    app.include_router(api_router)
    return app


app = create_app()
