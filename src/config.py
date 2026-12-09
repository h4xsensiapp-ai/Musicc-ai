"""Saari settings yahan se aati hain (environment variables se). Code mein secret mat likho."""
import os
from dataclasses import dataclass


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    # Pehle se bani keys, comma se alag: API_KEYS=MAFIA,dost1
    static_keys: tuple
    # Admin password (naye users ki key banane ke liye). Khali = admin band.
    admin_key: str
    # Keys wala database kahan rahega (Render free pe redeploy par reset hota hai)
    data_dir: str
    # YouTube bot-check se bachne ke liye optional cookies.txt
    cookies_file: str
    ip_rate_limit: int        # ek IP se per minute max requests (0 = off)
    default_key_limit: int    # har key ki default per minute limit
    cache_seconds: int        # gaane ka link kitni der yaad rakhna
    max_duration: int         # isse lamba track mana (seconds)
    max_active_streams: int   # ek saath kitne log gaana sun/download kar sakte
    max_parallel_extract: int # ek saath kitni YouTube searches
    search_results: int       # /search kitne results de


def load() -> Settings:
    keys = tuple(k.strip() for k in os.getenv("API_KEYS", "MAFIA").split(",") if k.strip())
    return Settings(
        static_keys=keys,
        admin_key=os.getenv("ADMIN_KEY", "").strip(),
        data_dir=os.getenv("DATA_DIR", "data"),
        cookies_file=os.getenv("COOKIES_FILE", ""),
        ip_rate_limit=_int("IP_RATE_LIMIT_PER_MINUTE", 60),
        default_key_limit=_int("DEFAULT_KEY_LIMIT_PER_MINUTE", 30),
        cache_seconds=_int("CACHE_SECONDS", 1800),
        max_duration=_int("MAX_DURATION_SECONDS", 1200),
        max_active_streams=_int("MAX_ACTIVE_STREAMS", 8),
        max_parallel_extract=_int("MAX_PARALLEL_EXTRACT", 3),
        search_results=_int("SEARCH_RESULTS", 8),
    )


settings = load()
