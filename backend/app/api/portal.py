from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, Response

_PORTAL_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'"
)


def _apply_security_headers(response: Response, *, is_index: bool) -> Response:
    response.headers["Content-Security-Policy"] = _PORTAL_CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if is_index:
        response.headers["Cache-Control"] = "no-store"
    return response


def mount_web_portal(app: FastAPI, web_dist_dir: str) -> None:
    """Serve built SPA static files from `web_dist_dir` with security headers."""
    if not web_dist_dir:
        return
    dist_path = Path(web_dist_dir).resolve()
    index_file = dist_path / "index.html"
    if not dist_path.is_dir() or not index_file.is_file():
        return

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_portal(full_path: str) -> Response:
        if full_path == "v1" or full_path.startswith("v1/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})

        if full_path:
            candidate = (dist_path / full_path).resolve()
            if candidate.is_relative_to(dist_path) and candidate.is_file():
                is_index = candidate == index_file
                return _apply_security_headers(
                    FileResponse(candidate),
                    is_index=is_index,
                )

        return _apply_security_headers(
            FileResponse(index_file),
            is_index=True,
        )
