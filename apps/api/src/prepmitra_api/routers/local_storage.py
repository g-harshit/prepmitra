"""Upload and download endpoints for the local storage backend.

Used only when STORAGE_BACKEND is "local". With Cloudflare R2 the browser
talks to R2 directly and these routes are not mounted. Each URL carries an
expiry time and an HMAC signature, so it works only for the one file and
action it was issued for.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from prepmitra_core.storage import LocalStorage

router = APIRouter(tags=["local-storage"])


def _storage(request: Request) -> LocalStorage:
    storage = request.app.state.storage
    if not isinstance(storage, LocalStorage):
        raise HTTPException(404, "Not found.")
    return storage


@router.put("/local-storage/{key:path}", status_code=204)
async def upload(key: str, exp: int, sig: str, request: Request) -> None:
    storage = _storage(request)
    if not storage.verify("PUT", key, exp, sig):
        raise HTTPException(403, "This upload link is invalid or has expired.")
    limit = request.app.state.settings.max_file_mb * 1024 * 1024
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise HTTPException(413, "The file is larger than the upload limit.")
        chunks.append(chunk)
    storage.put_bytes(key, b"".join(chunks), "application/pdf")


@router.get("/local-storage/{key:path}")
def download(key: str, exp: int, sig: str, request: Request) -> Response:
    storage = _storage(request)
    if not storage.verify("GET", key, exp, sig):
        raise HTTPException(403, "This download link is invalid or has expired.")
    return Response(storage.get_bytes(key), media_type="application/pdf")
