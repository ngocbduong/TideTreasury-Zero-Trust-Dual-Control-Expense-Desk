"""Stops a request before its body is read. FastAPI reads the whole body first and asks who is calling afterwards."""

from __future__ import annotations

import json
from typing import Optional

from app.ports.services import AuthenticationError, IdentityVerifierPort

_MB = 1024 * 1024
# Slightly above what the endpoints accept, so that their own, clearer message comes first
_LIMITS = (("/api/upload/", 51 * _MB), ("/api/vouching/", 61 * _MB), ("/api/agent/", 6 * _MB))
_DEFAULT_LIMIT = 12 * _MB  # pasted CSV: two million characters, some written as \uXXXX


class BodyGate:
    def __init__(self, app, identity: IdentityVerifierPort) -> None:
        self._app = app
        self._identity = identity

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] in {"GET", "HEAD", "OPTIONS"}:
            return await self._app(scope, receive, send)
        headers = {name.decode("latin-1").lower(): value.decode("latin-1") for name, value in scope["headers"]}
        try:
            self._identity.check_login(headers.get("authorization", ""))
        except AuthenticationError as exc:
            return await _refuse(send, 401, str(exc))

        limit = next((size for prefix, size in _LIMITS if scope["path"].startswith(prefix)), _DEFAULT_LIMIT)
        length = _length(headers.get("content-length"))
        if length is not None and length > limit:
            return await _refuse(send, 413, _too_large(limit))

        # The stated length may be missing, so the bytes are counted as well
        received, too_large, started = 0, False, False

        async def counted_receive():
            nonlocal received, too_large
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                too_large = True
                return {"type": "http.disconnect"}
            return message

        async def guarded_send(message) -> None:
            nonlocal started
            if too_large and not started:
                return
            started = True
            await send(message)

        try:
            await self._app(scope, counted_receive, guarded_send)
        except Exception:
            if not too_large or started:
                raise
        if too_large and not started:
            await _refuse(send, 413, _too_large(limit))


def _length(value: Optional[str]) -> Optional[int]:
    return int(value) if value and value.isascii() and value.isdigit() else None


def _too_large(limit: int) -> str:
    return f"This request is larger than {limit // _MB} MB."


async def _refuse(send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"connection", b"close")]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})
