"""
utils/cache.py
---------------
Simple file-based cache keyed by URL hash. Prevents re-scraping the
same page within a TTL window -- useful when iterating on the report
generation logic without hammering the same sites repeatedly.
"""

import hashlib
import json
import os
import time
from typing import Optional

import config
from logger import get_logger

logger = get_logger(__name__)

CACHE_TTL_SECONDS = 60 * 60 * 6  # 6 hours


def _cache_path(url: str) -> str:
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()
    return os.path.join(config.CACHE_DIR, f"{key}.json")


def get_cached(url: str) -> Optional[dict]:
    """Return cached scrape result for a URL, or None if missing/expired."""
    path = _cache_path(url)
    if not os.path.exists(path):
        return None

    try:
        with open(path, "r", encoding="utf-8") as f:
            entry = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"Cache read failed for {url}: {e}")
        return None

    if time.time() - entry.get("cached_at", 0) > CACHE_TTL_SECONDS:
        logger.debug(f"Cache expired for {url}")
        return None

    logger.debug(f"Cache hit for {url}")
    return entry.get("data")


def set_cached(url: str, data: dict) -> None:
    """Store a scrape result for a URL."""
    path = _cache_path(url)
    entry = {"url": url, "cached_at": time.time(), "data": data}
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(entry, f, ensure_ascii=False, indent=2)
    except OSError as e:
        logger.warning(f"Cache write failed for {url}: {e}")