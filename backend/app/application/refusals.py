"""Writes refused attempts to the audit log, but not without end: one person must not be able to fill it."""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any, Deque, Dict, Optional

from app.domain.models import Actor
from app.ports.repositories import UnitOfWork

LISTED_PER_WINDOW = 20
WINDOW_SECONDS = 60.0


class RefusalLog:
    def __init__(self) -> None:
        self._times: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def record(
        self,
        uow: UnitOfWork,
        actor: Actor,
        code: str,
        reason: str,
        expense_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """The attempt is refused in any case. This only decides whether it gets its own entry."""
        earlier = self._count(actor.id)
        if earlier > LISTED_PER_WINDOW:
            return
        listed = earlier < LISTED_PER_WINDOW
        uow.audit_ledger.append(
            actor_id=actor.id,
            actor_name=actor.name,
            action=f"BLOCKED_{code}" if listed else "REFUSALS_NOT_LISTED",
            expense_id=expense_id if listed else None,
            details=reason if listed else f"More than {LISTED_PER_WINDOW} refused attempts by {actor.name} in a minute. The next ones are not listed.",
            verified=False,
            metadata=metadata if listed else None,
        )
        uow.commit()

    def _count(self, actor_id: str) -> int:
        """How many attempts in this window already have an entry. Attempts without one do not extend the window."""
        now = time.monotonic()
        with self._lock:
            times = self._times.setdefault(actor_id, deque())
            while times and now - times[0] > WINDOW_SECONDS:
                times.popleft()
            count = len(times)
            if count <= LISTED_PER_WINDOW:
                times.append(now)
            return count
