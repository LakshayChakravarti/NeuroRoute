"""Serve the built workspace alongside the API without wrapping API streams."""

from pathlib import Path

from starlette.responses import FileResponse, JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
_BACKEND_PATHS = {"api", "docs", "redoc", "openapi.json"}


class Frontend:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"GET", "HEAD"}:
            await self.app(scope, receive, send)
            return
        path = scope["path"].lstrip("/")
        if path.partition("/")[0] in _BACKEND_PATHS:
            await self.app(scope, receive, send)
            return

        root = DIST.resolve()
        file = (root / path).resolve()
        if not file.is_relative_to(root):
            response = JSONResponse({"detail": "Not found."}, status_code=404)
        elif file.is_file():
            response = FileResponse(file, headers={"Cache-Control": "no-cache"})
        elif not Path(path).suffix and not path.startswith("assets/") and (root / "index.html").is_file():
            response = FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})
        else:
            response = JSONResponse({"detail": "Frontend file unavailable. Build frontend/dist before serving it."},
                                    status_code=404)
        await response(scope, receive, send)
