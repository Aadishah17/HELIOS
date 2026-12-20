"""Bounded pure calculations with original creation time and per-lookup cache status."""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache, wraps
from typing import Any

from .geo import Coord, get_geo


@dataclass
class Lookup:
    hit: bool = True
    created: datetime | None = None


_observation: ContextVar[Lookup | None] = ContextVar("result_lookup", default=None)


def observe[T](fn: Callable[..., T], *args: Any) -> tuple[T, Lookup]:
    """Observe this lookup only, including when another worker is hitting the LRU."""
    lookup = Lookup()
    token = _observation.set(lookup)
    try:
        return fn(*args), lookup
    finally:
        _observation.reset(token)


def geo_cache[**P, T](maxsize: int) -> Callable[[Callable[P, T]], Callable[P, T]]:
    """Key pure helper results by the projection active during this synchronous call."""

    def decorate(fn: Callable[P, T]) -> Callable[P, T]:
        @lru_cache(maxsize=maxsize)
        def compute(_scope: tuple[str, Coord, float], /, *args: Any, **kwargs: Any) -> T:
            return fn(*args, **kwargs)

        @wraps(fn)
        def get(*args: Any, **kwargs: Any) -> T:
            # Long-lived angle caches must not retain thousands of PROJ transformers.
            geo = get_geo()
            return compute((geo.area_id, geo.center, geo.radius_m), *args, **kwargs)

        return get

    return decorate


def result_cache[**P, T](maxsize: int) -> Callable[[Callable[P, T]], Callable[P, T]]:
    def decorate(fn: Callable[P, T]) -> Callable[P, T]:
        @geo_cache(maxsize=maxsize)
        def compute(*args: Any, **kwargs: Any) -> tuple[T, datetime]:
            # Only misses enter compute. A nested call can never make a missed
            # outer result a hit. The outermost return supplies its timestamp.
            if (lookup := _observation.get()) is not None:
                lookup.hit = False
            value = fn(*args, **kwargs)
            return value, datetime.now(UTC)

        @wraps(fn)
        def get(*args: Any, **kwargs: Any) -> T:
            value, created = compute(*args, **kwargs)
            if (lookup := _observation.get()) is not None:
                lookup.created = created
            return value

        return get

    return decorate
