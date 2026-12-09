"""A small in-memory sliding-window limiter. Enough for one server process; with several workers
or servers, each keeps its own counts (use a shared store such as Redis if you scale out)."""
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.hits = defaultdict(deque)

    def _trim(self, key, window):
        q, now = self.hits[key], self.clock()
        while q and now - q[0] > window:
            q.popleft()
        return q

    def blocked(self, key, limit, window):
        """Seconds to wait before `key` may try again, or 0 if it is under the limit."""
        q = self._trim(key, window)
        if len(q) >= limit:
            return max(1, int(window - (self.clock() - q[0])) + 1)
        return 0

    def hit(self, key, window):
        self._trim(key, window).append(self.clock())

    def clear(self, key):
        self.hits.pop(key, None)
