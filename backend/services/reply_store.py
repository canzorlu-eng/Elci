"""Staff replies kept in memory only, per request, for a short time (Roadmap D11, D21).

Replies are never written to SQLite or disk: they exist so the kiosk that sent a request can
show what staff answered, and they disappear after `ttl_s` or when the app stops.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from backend.schemas.speech import StaffReply


@dataclass(frozen=True)
class _Stored:
    reply: StaffReply
    expires_at: float


class ReplyStore:
    def __init__(
        self, *, ttl_s: float, max_per_request: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._ttl_s = ttl_s
        self._max = max_per_request
        self._clock = clock
        self._lock = threading.Lock()  # sync endpoints run in a thread pool
        self._items: dict[str, tuple[_Stored, ...]] = {}

    def _live(self, now: float) -> dict[str, tuple[_Stored, ...]]:
        kept = {
            key: tuple(item for item in items if item.expires_at > now)
            for key, items in self._items.items()
        }
        return {key: items for key, items in kept.items() if items}

    def add(self, reply: StaffReply) -> None:
        with self._lock:
            now = self._clock()
            live = self._live(now)
            current = live.get(reply.request_id, ())
            stored = (*current, _Stored(reply, now + self._ttl_s))[-self._max :]
            self._items = {**live, reply.request_id: stored}

    def replies(self, request_id: str) -> tuple[StaffReply, ...]:
        """Oldest first; expired replies are already gone."""
        with self._lock:
            now = self._clock()
            items = self._items.get(request_id, ())
            return tuple(item.reply for item in items if item.expires_at > now)
