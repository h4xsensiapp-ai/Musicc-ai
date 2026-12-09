"""
Zad Music API
  /info      ?song=NAAM (ya id=VIDEOID) &key=KEY   -> JSON
  /play      ?song=NAAM &key=KEY                   -> gaana chalao
  /download  ?song=NAAM &key=KEY                   -> file download
  /search    ?q=NAAM &key=KEY                      -> kai results (id ke saath)
  /admin/... (X-Admin-Key header)                  -> keys banao/dekho/hatao
Chalane ka tarika:  uvicorn src.main:app --host 0.0.0.0 --port 8000
"""
import hmac
import logging
import os
from urllib.parse import quote

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src import __version__
from src.config import settings
from src.keystore import KeyStore
from src.ratelimit import RateLimiter
from src.stream import Stale, stream
from src.ytdl import get_track, search

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
log = logging.getLogger("api")

app = FastAPI(title="Zad Music API", version=__version__)
store = KeyStore(os.path.join(settings.data_dir, "keys.db"), settings.static_keys, settings.default_key_limit)
limiter = RateLimiter()


# ---------- CORS: taaki kisi bhi music website ka JavaScript is API ko call kar sake ----------
# CORS_ORIGINS=*  (sab websites)  ya  https://meri-site.com,https://doosri.com
_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Content-Range", "Accept-Ranges", "Content-Length", "Content-Disposition"],
)


# ---------- errors: hamesha JSON {"error": "..."} ----------
@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


@app.exception_handler(Exception)
async def any_error(_: Request, exc: Exception):
    log.exception("Unhandled: %s", exc)
    return JSONResponse({"error": "Internal server error"}, status_code=500)


# ---------- auth ----------
def auth(request: Request, key: str | None, header_key: str | None) -> str:
    """Key check + rate limit. Key ?key=... se ya X-API-Key header se aa sakti hai."""
    key = (key or header_key or "").strip()
    if not key:
        raise HTTPException(401, "Key missing. URL mein &key=TUMHARI_KEY lagao")
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (
        request.client.host if request.client else "unknown")
    wait = limiter.hit("ip:" + ip, settings.ip_rate_limit)
    if wait:
        raise HTTPException(429, "Bahut zyada requests (IP)", headers={"Retry-After": str(wait)})
    row = store.get(key)
    if not row:
        raise HTTPException(403, "Key galat hai")
    wait = limiter.hit("key:" + key, row["limit_per_min"])
    if wait:
        raise HTTPException(429, "Is key ki limit poori ho gayi", headers={"Retry-After": str(wait)})
    store.hit(key)
    return key


def admin(x_admin_key: str | None) -> None:
    if not settings.admin_key:
        raise HTTPException(404, "Admin band hai (ADMIN_KEY set nahi)")
    if not hmac.compare_digest((x_admin_key or "").encode(), settings.admin_key.encode()):
        raise HTTPException(403, "Admin key galat hai")


# ---------- public routes ----------
@app.get("/", tags=["system"])
async def root():
    return {
        "name": "Zad Music API", "version": __version__, "status": "ok",
        "endpoints": {
            "play": "/play?song=Lofar&key=YOUR_KEY",
            "download": "/download?song=Lofar&key=YOUR_KEY",
            "info": "/info?song=Lofar&key=YOUR_KEY",
            "search": "/search?q=Lofar&key=YOUR_KEY",
        },
    }


@app.get("/health", tags=["system"])
async def health():
    return {"status": "ok"}


@app.get("/search", tags=["music"])
async def search_route(request: Request, q: str = Query(..., max_length=100), key: str | None = None,
                       x_api_key: str | None = Header(None)):
    auth(request, key, x_api_key)
    return {"query": q, "results": await search(q, settings.search_results)}


@app.get("/info", tags=["music"])
async def info(request: Request, song: str | None = Query(None, max_length=100),
               id: str | None = Query(None, max_length=11), key: str | None = None,
               x_api_key: str | None = Header(None)):
    k = auth(request, key, x_api_key)
    d = await get_track(song, id, fresh=False)
    base = str(request.base_url).rstrip("/")
    q = f"id={quote(d['id'])}&key={quote(k)}"
    return {
        "id": d["id"], "title": d["title"], "artist": d["artist"], "duration": d["duration"],
        "thumbnail": d["thumbnail"], "youtube": d["webpage_url"], "format": d["ext"],
        "play_url": f"{base}/play?{q}", "download_url": f"{base}/download?{q}",
    }


async def _serve(request, song, id, key, x_api_key, attachment):
    auth(request, key, x_api_key)
    try:
        return await stream(await get_track(song, id), request, attachment)
    except Stale:  # link expire ho gaya tha, naya nikaalo
        return await stream(await get_track(song, id, fresh=True), request, attachment)


@app.get("/play", tags=["music"])
async def play(request: Request, song: str | None = Query(None, max_length=100),
               id: str | None = Query(None, max_length=11), key: str | None = None,
               x_api_key: str | None = Header(None)):
    return await _serve(request, song, id, key, x_api_key, attachment=False)


@app.get("/download", tags=["music"])
async def download(request: Request, song: str | None = Query(None, max_length=100),
                   id: str | None = Query(None, max_length=11), key: str | None = None,
                   x_api_key: str | None = Header(None)):
    return await _serve(request, song, id, key, x_api_key, attachment=True)


# ---------- admin: naye users ke liye keys ----------
@app.post("/admin/keys", tags=["admin"])
async def create_key(name: str = Query(..., max_length=50), limit: int | None = Query(None, ge=1, le=1000),
                     x_admin_key: str | None = Header(None)):
    admin(x_admin_key)
    return {"name": name, "key": store.create(name, limit)}


@app.get("/admin/keys", tags=["admin"])
async def list_keys(x_admin_key: str | None = Header(None)):
    admin(x_admin_key)
    return {"keys": store.list()}


@app.delete("/admin/keys/{key}", tags=["admin"])
async def delete_key(key: str, x_admin_key: str | None = Header(None)):
    admin(x_admin_key)
    if not store.delete(key):
        raise HTTPException(404, "Key nahi mili")
    return {"deleted": key}
