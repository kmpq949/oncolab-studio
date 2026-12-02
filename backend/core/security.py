"""Enterprise local-first security primitives: Origin/CORS guard, path containment, checksums, and token auth."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from pathlib import Path

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

LOCALHOST_ORIGIN_RE = re.compile(r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$", re.IGNORECASE)
ALLOWED_UPLOAD_EXTENSIONS = {
    ".csv",
    ".tsv",
    ".txt",
    ".xlsx",
    ".xls",
    ".parquet",
    ".json",
    ".zip",
    ".tif",
    ".tiff",
    ".png",
    ".jpg",
    ".jpeg",
    ".fcs",
}
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def validate_safe_path(target_path: str | Path, allowed_roots: Iterable[str | Path]) -> Path:
    """Resolve symlinks and verify that target_path lies strictly within one of allowed_roots.

    Raises HTTPException(403) on path traversal or disallowed root access.
    """
    raw = str(target_path).strip()
    if not raw or "\x00" in raw:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid filesystem path.")

    resolved = Path(raw).expanduser().resolve()
    roots = [Path(r).expanduser().resolve() for r in allowed_roots if str(r).strip()]
    for root in roots:
        try:
            resolved.relative_to(root)
            return resolved
        except ValueError:
            continue
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied: path is outside configured OncoLab Studio allowed storage directories.",
    )


def validate_upload_filename(filename: str) -> str:
    """Validate uploaded filename and extension against allowlist."""
    clean = Path(filename or "").name.strip()
    if not clean or clean in {".", ".."} or "\x00" in clean:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid upload filename.")
    ext = Path(clean).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_UPLOAD_EXTENSIONS)}",
        )
    return clean


def compute_sha256_bytes(data: bytes) -> str:
    """Compute SHA-256 hex digest of an in-memory buffer."""
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path) -> str:
    """Stream-compute SHA-256 hex digest of a file on disk."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class LocalSecurityMiddleware(BaseHTTPMiddleware):
    """Reject non-localhost Origin headers and optionally enforce X-OncoLab-Token on mutating routes."""

    def __init__(self, app, get_auth_token) -> None:
        super().__init__(app)
        self._get_auth_token = get_auth_token

    async def dispatch(self, request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and not LOCALHOST_ORIGIN_RE.match(origin.strip()):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "detail": f"Forbidden Origin '{origin}'. OncoLab Studio accepts localhost origins only."
                },
            )

        expected_token = self._get_auth_token()
        if expected_token and request.method.upper() in MUTATING_METHODS and request.url.path.startswith("/api/"):
            provided = request.headers.get("x-oncolab-token", "").strip()
            if provided != expected_token:
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"detail": "Missing or invalid X-OncoLab-Token header."},
                )

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response
