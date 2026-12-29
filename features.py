"""Rollback switches and call budgets. Both are read from the environment; nothing here writes to storage.

MNFZ_FEATURE_SUGGEST=0   assistants can read but not add marks or ideas (saved work stays)
MNFZ_FEATURE_MARGINS=0   the reader falls back to the plain notes list
MNFZ_FEATURE_FOLLOW=1    offer the 60-second "Follow assistant" window (off until the cost gate is cleared)
MNFZ_FEATURE_SHARE=0     assistants no longer get word meanings, who saved an idea, or only what is new
MNFZ_FEATURE_COLLECT=0   assistants save ideas one at a time again
MNFZ_FEATURE_TOGETHER=0  no shared books: the pages, the menu link and the assistant tools go away (notes stay stored)
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque

from errors import ApiError

_DEFAULTS = {"SUGGEST": "1", "MARGINS": "1", "FOLLOW": "0", "SHARE": "1", "COLLECT": "1",
             "TOGETHER": "1"}
# calls allowed per window: one assistant per minute, one reader per hour, the whole service per hour
BUDGETS = (("grant", 120, 60), ("owner", 1200, 3600), ("all", 6000, 3600))
_calls: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def on(name: str) -> bool:
    return os.environ.get(f"MNFZ_FEATURE_{name}", _DEFAULTS[name]) != "0"


def client_flags() -> dict:
    """Only what differs from the defaults, so the page needs nothing extra normally."""
    return {name.lower(): on(name) for name, default in _DEFAULTS.items() if on(name) != (default != "0")}


def spend(grant: str, owner: str, now: float | None = None) -> None:
    """Refuse optional assistant work before it grows the bill. In memory: the web service is one container."""
    now = time.time() if now is None else now
    keys = {"grant": f"g:{grant}", "owner": f"o:{owner}", "all": "all"}
    with _lock:
        for name, limit, window in BUDGETS:
            seen = _calls[keys[name]]
            while seen and seen[0] <= now - window:
                seen.popleft()
            if len(seen) >= limit:
                raise ApiError("RATE_LIMITED", retry_after=max(1, int(seen[0] + window - now)))
        for name, _, _ in BUDGETS:
            _calls[keys[name]].append(now)
