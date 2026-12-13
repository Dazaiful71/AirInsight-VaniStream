"""
Small in-process limits for a public deployment: per-client request rate and bounded chat sessions.

The server runs as a single process (the FAISS index lives in memory), so in-memory state is enough;
nothing here is shared across workers.
"""

from __future__ import annotations

import ipaddress
import threading
import time
from collections import OrderedDict, deque
from typing import Optional


def client_id(peer_host: str, forwarded_for: Optional[str], trust_proxy: bool) -> str:
    """The address to rate-limit on. Behind a trusted reverse proxy the peer is the proxy, so use the
    nearest public address in X-Forwarded-For, read right to left: proxies append, so entries a client
    wrote itself are further left and are never preferred over what the proxy saw."""
    if trust_proxy and forwarded_for:
        for part in reversed([p.strip() for p in forwarded_for.split(",") if p.strip()]):
            try:
                ip = ipaddress.ip_address(part)
            except ValueError:
                continue
            if not (ip.is_private or ip.is_loopback or ip.is_link_local):
                return str(ip)
    return peer_host or "unknown"


class RateLimiter:
    """Sliding-window limits: `per_minute` and `per_day` per key, plus `global_per_day` across all keys.
    A limit of 0 disables it."""

    def __init__(self, per_minute: int, per_day: int, global_per_day: int = 0, max_keys: int = 10000):
        self.per_minute, self.per_day, self.global_per_day = per_minute, per_day, global_per_day
        self.max_keys = max_keys
        self._hits: "OrderedDict[str, deque]" = OrderedDict()
        self._global: deque = deque()
        self._lock = threading.Lock()

    def check(self, key: str, now: Optional[float] = None) -> Optional[int]:
        """Record a request. Returns None when allowed, else the seconds to wait before retrying."""
        now = time.time() if now is None else now
        with self._lock:
            while self._global and now - self._global[0] >= 86400:
                self._global.popleft()
            hits = self._hits.get(key)
            if hits is None:
                hits = self._hits[key] = deque()
                while len(self._hits) > self.max_keys:
                    self._hits.popitem(last=False)
            self._hits.move_to_end(key)
            while hits and now - hits[0] >= 86400:
                hits.popleft()
            if self.global_per_day and len(self._global) >= self.global_per_day:
                return max(1, int(86400 - (now - self._global[0])))
            if self.per_day and len(hits) >= self.per_day:
                return max(1, int(86400 - (now - hits[0])))
            if self.per_minute:
                recent = [t for t in hits if now - t < 60]
                if len(recent) >= self.per_minute:
                    return max(1, int(60 - (now - recent[0])))
            hits.append(now)
            self._global.append(now)
            return None


class SessionStore:
    """Chat history per session id, with an idle timeout and a cap on the number of sessions."""

    def __init__(self, ttl_seconds: int = 3600, max_sessions: int = 2000, max_turns: int = 20):
        self.ttl, self.max_sessions, self.max_turns = ttl_seconds, max_sessions, max_turns
        self._data: "OrderedDict[str, tuple[float, list[dict]]]" = OrderedDict()
        self._lock = threading.Lock()

    def _prune(self, now: float) -> None:
        while self._data:
            sid, (ts, _) = next(iter(self._data.items()))
            if now - ts < self.ttl and len(self._data) <= self.max_sessions:
                break
            self._data.popitem(last=False)

    def get(self, sid: str, now: Optional[float] = None) -> list[dict]:
        now = time.time() if now is None else now
        with self._lock:
            self._prune(now)
            entry = self._data.get(sid)
            return list(entry[1]) if entry else []

    def append(self, sid: str, turns: list[dict], now: Optional[float] = None) -> None:
        now = time.time() if now is None else now
        with self._lock:
            history = self._data.pop(sid, (now, []))[1]
            self._data[sid] = (now, (history + turns)[-self.max_turns:])
            self._prune(now)

    def __len__(self) -> int:
        return len(self._data)
