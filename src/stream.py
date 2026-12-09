"""Audio ko apne server se hokar user tak bhejna (proxy). Range support = seek kaam karega."""
import logging
import re
from urllib.parse import quote

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse

from src.config import settings

log = logging.getLogger("stream")

CHUNK = 8 * 1024 * 1024  # YouTube chhote-chhote range requests pasand karta hai
MIME = {"m4a": "audio/mp4", "mp4": "audio/mp4", "webm": "audio/webm", "mp3": "audio/mpeg", "opus": "audio/ogg"}
_active = 0  # abhi kitne streams chal rahe


class Stale(Exception):
    """Purana (expire) YouTube link."""


async def stream(d: dict, request: Request, attachment: bool) -> StreamingResponse:
    global _active
    if _active >= settings.max_active_streams:
        raise HTTPException(503, "Server abhi busy hai, thodi der baad try karo", headers={"Retry-After": "10"})

    mime = MIME.get(d["ext"], "audio/mp4")
    headers = dict(d["headers"])
    client = httpx.AsyncClient(timeout=30, follow_redirects=True)

    # 1 byte maang kar poori file ka size pata karo
    try:
        probe = await client.get(d["stream_url"], headers={**headers, "Range": "bytes=0-0"})
    except Exception:
        await client.aclose()
        raise HTTPException(502, "Audio stream khul nahi paayi")
    if probe.status_code in (403, 404, 410):
        await client.aclose()
        raise Stale()
    try:
        total = int(probe.headers.get("content-range", "/0").split("/")[-1])
    except ValueError:
        total = 0
    if total <= 0 and probe.status_code == 200:
        total = len(probe.content)
    if total <= 0:
        await client.aclose()
        raise HTTPException(502, "Audio ka size nahi mila")

    # Browser ne Range maanga (seek) to wahi hissa bhejo
    start, end, status = 0, total - 1, 200
    m = re.match(r"bytes=(\d*)-(\d*)", request.headers.get("range", ""))
    if m and (m.group(1) or m.group(2)):
        if m.group(1):
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else total - 1
        else:
            start = max(0, total - int(m.group(2)))
        end = min(end, total - 1)
        if start > end:
            await client.aclose()
            raise HTTPException(416, "Range galat hai")
        status = 206

    async def body():
        global _active
        _active += 1
        try:
            pos = start
            while pos <= end:
                stop = min(pos + CHUNK - 1, end)
                async with client.stream("GET", d["stream_url"], headers={**headers, "Range": f"bytes={pos}-{stop}"}) as r:
                    if r.status_code not in (200, 206):
                        log.warning("chunk status %s", r.status_code)
                        return
                    async for part in r.aiter_bytes(64 * 1024):
                        yield part
                pos = stop + 1
        finally:
            _active -= 1
            await client.aclose()

    safe = re.sub(r"[^\w\- ]", "", d["title"], flags=re.UNICODE).strip() or "song"
    fname = f"{safe}.{d['ext']}"
    ascii_name = fname.encode("ascii", "ignore").decode() or f"song.{d['ext']}"
    h = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(end - start + 1),
        "Content-Disposition": f"{'attachment' if attachment else 'inline'}; "
                               f"filename=\"{ascii_name}\"; filename*=UTF-8''{quote(fname)}",
        "Cache-Control": "no-store",
    }
    if status == 206:
        h["Content-Range"] = f"bytes {start}-{end}/{total}"
    return StreamingResponse(body(), status_code=status, media_type=mime, headers=h)
