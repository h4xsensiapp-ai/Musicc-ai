"""Simple rate limiter: ek naam (IP ya key) ek minute mein limit se zyada request na kare."""
import time


class RateLimiter:
    def __init__(self, window: int = 60):
        self.window = window
        self._hits: dict[str, list[float]] = {}

    def hit(self, name: str, limit: int) -> int:
        """0 = allowed, warna kitne second ruko."""
        if limit <= 0:
            return 0
        now = time.monotonic()
        hits = [t for t in self._hits.get(name, []) if now - t < self.window]
        if len(hits) >= limit:
            self._hits[name] = hits
            return max(1, int(self.window - (now - hits[0])) + 1)
        hits.append(now)
        self._hits[name] = hits
        if len(self._hits) > 10000:  # memory bachane ke liye
            self._hits.clear()
        return 0
