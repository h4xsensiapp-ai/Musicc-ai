"""YouTube se gaana dhundhna aur uska audio link nikalna (yt-dlp se)."""
import asyncio
import logging
import re
import time

import yt_dlp
from fastapi import HTTPException

from src.config import settings

log = logging.getLogger("ytdl")

# Sirf seedha https audio chahiye (HLS/m3u8 ko hum proxy nahi kar sakte)
FORMAT = "bestaudio[ext=m4a][protocol^=http]/bestaudio[protocol^=http]/best[protocol^=http]"
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")

_cache: dict[str, tuple[float, dict]] = {}
_sem: asyncio.Semaphore | None = None


def _semaphore() -> asyncio.Semaphore:
    global _sem
    if _sem is None:
        _sem = asyncio.Semaphore(settings.max_parallel_extract)
    return _sem


def _opts(extra: dict | None = None, flat: bool = False) -> dict:
    o = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "retries": 3,
    }
    if flat:
        o["extract_flat"] = True
    else:
        o["format"] = FORMAT
    if settings.cookies_file:
        import os
        if os.path.exists(settings.cookies_file):
            o["cookiefile"] = settings.cookies_file
    o.update(extra or {})
    return o


def _prune() -> None:
    now = time.time()
    for k in [k for k, (t, _) in _cache.items() if now - t > settings.cache_seconds]:
        _cache.pop(k, None)


def _query(song: str | None, vid: str | None) -> tuple[str, str]:
    """(yt-dlp ko dene wali query, cache ki key)"""
    if vid:
        if not VIDEO_ID.match(vid):
            raise HTTPException(422, "id galat hai (YouTube video id 11 characters ki hoti hai)")
        return f"https://www.youtube.com/watch?v={vid}", f"id:{vid}"
    song = (song or "").strip()
    if not song or any(ord(c) < 32 for c in song):
        raise HTTPException(422, "song ya id dena zaroori hai")
    return f"ytsearch1:{song}", f"s:{song.lower()}"


def _extract(query: str, ck: str, fresh: bool) -> dict:
    _prune()
    hit = _cache.get(ck)
    if hit and not fresh:
        return hit[1]

    info, last = None, None
    # Pehli koshish normal; fail ho to doosre YouTube clients try karo
    for extra in ({}, {"extractor_args": {"youtube": {"player_client": ["tv", "ios", "web"]}}}):
        try:
            with yt_dlp.YoutubeDL(_opts(extra)) as ydl:
                info = ydl.extract_info(query, download=False)
            if info:
                break
        except Exception as e:  # yt-dlp kai tarah ke error deta hai
            last = e
            log.warning("yt-dlp fail %r: %s", query, e)

    if not info:
        if last:
            raise HTTPException(502, "YouTube se gaana nahi mila abhi (block/badlav). Thodi der baad try karo")
        raise HTTPException(404, "Song not found")
    v = (info.get("entries") or [None])[0] if "entries" in info else info
    if not v:
        raise HTTPException(404, "Song not found")
    if (v.get("duration") or 0) > settings.max_duration:
        raise HTTPException(422, "Track bahut lamba hai")
    if not v.get("url"):
        raise HTTPException(502, "Audio stream nahi mili")

    data = {
        "id": v.get("id"),
        "title": v.get("title") or "song",
        "artist": v.get("artist") or v.get("uploader") or v.get("channel"),
        "duration": v.get("duration"),
        "thumbnail": v.get("thumbnail"),
        "webpage_url": v.get("webpage_url"),
        "ext": v.get("ext") or "m4a",
        "stream_url": v["url"],
        "headers": v.get("http_headers") or {},
    }
    _cache[ck] = (time.time(), data)
    return data


async def get_track(song: str | None, vid: str | None, fresh: bool = False) -> dict:
    query, ck = _query(song, vid)
    async with _semaphore():
        return await asyncio.to_thread(_extract, query, ck, fresh)


def _search(q: str, n: int) -> list[dict]:
    try:
        with yt_dlp.YoutubeDL(_opts(flat=True)) as ydl:
            info = ydl.extract_info(f"ytsearch{n}:{q}", download=False)
    except Exception as e:
        log.warning("search fail %r: %s", q, e)
        raise HTTPException(502, "Search abhi nahi ho paayi")
    out = []
    for e in (info or {}).get("entries") or []:
        if e and e.get("id"):
            out.append({
                "id": e["id"],
                "title": e.get("title"),
                "artist": e.get("uploader") or e.get("channel"),
                "duration": e.get("duration"),
            })
    return out


async def search(q: str, n: int) -> list[dict]:
    q = q.strip()
    if not q:
        raise HTTPException(422, "q dena zaroori hai")
    async with _semaphore():
        return await asyncio.to_thread(_search, q, n)
