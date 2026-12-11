"""Bounded in-memory look-back for one local acquisition stream."""

from collections import deque
from threading import Lock


class Lookback:
    """Retain immutable samples in a trailing UTC window and under a byte cap."""

    def __init__(self, window_ns: int, max_bytes: int):
        if window_ns <= 0 or max_bytes <= 0:
            raise ValueError("positive retention limits required")
        self._window_ns = window_ns
        self._max_bytes = max_bytes
        self._frames = deque()
        self._size = 0
        self._last_ns = None
        self._lock = Lock()

    def append(self, utc_ns: int, payload: bytes) -> None:
        if type(utc_ns) is not int or not isinstance(payload, bytes):
            raise TypeError("integer UTC timestamp and immutable bytes required")
        if not 0 < len(payload) <= self._max_bytes:
            raise ValueError("payload exceeds the retention limits")
        with self._lock:
            if self._last_ns is not None and utc_ns <= self._last_ns:
                raise ValueError("timestamps must increase")
            self._last_ns = utc_ns
            self._frames.append((utc_ns, payload))
            self._size += len(payload)
            self._prune(utc_ns)

    def _prune(self, now_ns: int) -> None:
        cutoff = now_ns - self._window_ns
        while self._frames and (self._frames[0][0] < cutoff or self._size > self._max_bytes):
            _, payload = self._frames.popleft()
            self._size -= len(payload)

    def read(self, start_ns: int, end_ns: int, *, now_ns: int) -> tuple:
        """Return a snapshot of retained frames within the inclusive UTC range."""
        if not start_ns <= end_ns <= now_ns:
            raise ValueError("invalid look-back interval")
        with self._lock:
            if self._last_ns is not None and now_ns < self._last_ns:
                raise ValueError("current UTC precedes the newest frame")
            self._prune(now_ns)
            return tuple(frame for frame in self._frames if start_ns <= frame[0] <= end_ns)
