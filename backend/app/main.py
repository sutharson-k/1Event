import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.config.settings import get_settings
from app.errors import ApiError
from app.routers import system

log = logging.getLogger("eventhub")
app = FastAPI(title="RMKCET Event Hub API", version="0.1.0", openapi_url="/api/v1/openapi.json", docs_url="/api/v1/docs")


def _error(request: Request, status: int, code: str, message: str, **extra):
    rid = getattr(request.state, "request_id", None)
    return JSONResponse({"error": {"code": code, "message": message, "requestId": rid, **extra}}, status)


@app.exception_handler(ApiError)
async def api_error(request: Request, err: ApiError):
    return _error(request, err.status, err.code, err.message)


@app.exception_handler(HTTPException)
async def http_error(request: Request, err: HTTPException):
    return _error(request, err.status_code, "http_error", str(err.detail))


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, err: RequestValidationError):
    fields = [{"field": ".".join(map(str, e["loc"][1:])), "message": e["msg"]} for e in err.errors()]
    return _error(request, 422, "invalid_input", "Check the highlighted fields.", fields=fields)


@app.middleware("http")
async def request_id(request: Request, call_next):
    request.state.request_id = uuid.uuid4().hex
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled request_id=%s path=%s", request.state.request_id, request.url.path)
        response = _error(request, 500, "server_error", "Something went wrong. Please try again.")
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().allowed_origins),
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    expose_headers=["X-Request-ID"],
)
app.include_router(system.router, prefix="/api/v1")
