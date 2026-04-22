"""
Search Cache — Caches Semantic Scholar search results to avoid redundant API calls.

Currently uses a JSON file backend for simplicity.
Designed with a clean interface so the backend can be swapped to SQLite/Redis
by simply changing the backend class without modifying calling code.
"""

import hashlib
import json
import os
import time
from abc import ABC, abstractmethod
from pathlib import Path

# Default cache directory
CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "cache"

# Default TTL: 7 days (in seconds)
DEFAULT_TTL = 5 * 365 * 24 * 60 * 60


class CacheBackend(ABC):
    """Abstract cache backend — swap implementations without changing calling code."""

    @abstractmethod
    def get(self, key: str) -> dict | None:
        """Retrieve a cached entry by key. Returns None if not found or expired."""
        ...

    @abstractmethod
    def set(self, key: str, data: list[dict], query: str) -> None:
        """Store search results under the given key."""
        ...

    @abstractmethod
    def clear(self) -> int:
        """Clear all cached entries. Returns number of entries cleared."""
        ...

    @abstractmethod
    def stats(self) -> dict:
        """Return cache statistics (total entries, size, etc.)."""
        ...


class JSONFileCache(CacheBackend):
    """JSON file-based cache backend.

    Each query gets its own JSON file keyed by a hash of the query + limit.
    Fast enough for prototype use; easy to inspect/debug.
    """

    def __init__(self, cache_dir: Path = CACHE_DIR, ttl: int = DEFAULT_TTL, namespace : str ="default"):
        self.cache_dir = cache_dir / namespace
        self.ttl = ttl
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _make_key(self, query: str, limit: int = 3) -> str:
        """Create a deterministic cache key from query + limit."""
        raw = f"{query.strip().lower()}|{limit}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def _filepath(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json"

    def get(self, key: str) -> dict | None:
        """Retrieve cached data if it exists and hasn't expired."""
        filepath = self._filepath(key)

        if not filepath.exists():
            return None

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                entry = json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

        # Check TTL
        cached_at = entry.get("cached_at", 0)
        print(cached_at)
        if time.time() - cached_at > self.ttl:
            filepath.unlink(missing_ok=True)
            return None

        return entry

    def set(self, key: str, data: list[dict], query: str) -> None:
        """Store search results as a JSON file."""
        entry = {
            "query": query,
            "cached_at": time.time(),
            "results": data,
        }

        filepath = self._filepath(key)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(entry, f, ensure_ascii=False, indent=2)

    def clear(self) -> int:
        """Delete all cache files."""
        count = 0
        for f in self.cache_dir.glob("*.json"):
            f.unlink(missing_ok=True)
            count += 1
        return count

    def stats(self) -> dict:
        """Return cache folder stats."""
        files = list(self.cache_dir.glob("*.json"))
        total_size = sum(f.stat().st_size for f in files)
        return {
            "entries": len(files),
            "size_bytes": total_size,
            "size_kb": round(total_size / 1024, 1),
            "cache_dir": str(self.cache_dir),
        }


_cache_instances: dict[str, CacheBackend] = {}


def get_cache(backend: str = "json", **kwargs) -> CacheBackend:
    """Get or create the cache instance.

    Args:
        backend: "json" (default). Future: "sqlite", "redis".
        namespace: A string to distinguish different cache namespaces.
        **kwargs: Passed to the backend constructor (e.g. cache_dir, ttl).

    Returns:
        CacheBackend instance.
    """
    global _cache_instances
    namespace = kwargs.get("namespace", "default")
    if namespace not in _cache_instances:
        if backend == "json":
            _cache_instances[namespace] = JSONFileCache(**kwargs)
        else:
            raise ValueError(f"Unsupported cache backend: {backend}")
    return _cache_instances[namespace]

