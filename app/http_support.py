import json
import logging
from time import perf_counter
from uuid import uuid4

from fastapi import Request
from fastapi.responses import JSONResponse


logger = logging.getLogger("releaseguard")


async def request_logging(request: Request, call_next):
    request_id = str(uuid4())
    request.state.request_id = request_id
    start = perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    logger.info(json.dumps({
        "event": "request", "request_id": request_id,
        "method": request.method, "path": request.url.path,
        "status": response.status_code, "duration_ms": round((perf_counter() - start) * 1000, 2),
    }))
    return response


class BodyLimitMiddleware:
    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size = 0

        async def limited_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > self.max_bytes:
                from starlette.exceptions import HTTPException
                raise HTTPException(413, "Request exceeds the upload size limit.")
            return message

        await self.app(scope, limited_receive, send)


def error_response(request: Request, status: int, message: str):
    return JSONResponse(status_code=status, content={
        "detail": message,
        "request_id": getattr(request.state, "request_id", None),
    })
