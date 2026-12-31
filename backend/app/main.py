"""Builds the web application: python -m uvicorn app.main:app"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.adapters.http import agent, audit, payments
from app.adapters.http.errors import add_error_handlers
from app.adapters.http.gate import BodyGate
from app.container import AppContainer, llm_from_environment
from app.ports.llm import LlmPort


def _allowed_hosts() -> List[str]:
    """This computer, the configured address of the app, and ALLOWED_HOSTS (comma-separated)."""
    own = urlsplit(os.environ.get("APP_ORIGIN", "")).hostname
    extra = os.environ.get("ALLOWED_HOSTS", "").split(",")
    return ["localhost", "127.0.0.1", *(h.strip().lower() for h in [own or "", *extra] if h.strip())]


def create_app(db_path: str | Path | None = None, llm: Optional[LlmPort] = None) -> FastAPI:
    app = FastAPI(
        title="TideTreasury v2.0 — Zero-Trust Dual-Control & GRC API",
        version="2.0.0",
        docs_url=None,
    )
    app.state.container = AppContainer(
        db_path or os.environ.get("TIDETREASURY_DB", "tidetreasury.db"), llm or llm_from_environment()
    )

    @app.get("/docs", include_in_schema=False)
    def custom_swagger_ui():
        return get_swagger_ui_html(
            openapi_url=app.openapi_url or "/openapi.json",
            title=f"{app.title} — Swagger UI",
            swagger_js_url="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui-bundle.min.js",
            swagger_css_url="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui.min.css",
        )

    app.add_middleware(BodyGate, identity=app.state.container.identity)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5174", "http://127.0.0.1:5174"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    # Outermost. Otherwise a web page whose name points to this computer could use the app as its own server
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_allowed_hosts(), www_redirect=False)
    add_error_handlers(app)
    for area in (payments, agent, audit):
        app.include_router(area.router)
    return app


app = create_app()
