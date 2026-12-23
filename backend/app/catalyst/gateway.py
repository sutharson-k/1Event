"""The only way this application reaches the Catalyst SDK.

zcatalyst-sdk keeps credentials on the current thread and does not clear them.
FastAPI reuses threads, so a request without credentials could otherwise act
as whoever used the thread before it.
"""
import threading
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Iterator, Literal

import zcatalyst_sdk
from starlette.requests import Request

from app.errors import ApiError

_THREAD_STORE = "__zc_local"
# Set by Catalyst on every AppSail request (checked live, December 2026). It forwards a
# caller's own copies alongside, so repeats are refused and anything else is dropped.
_PLATFORM_HEADERS = {
    "x-zc-projectid", "x-zc-project-domain", "x-zc-project-key", "x-zc-project-secret-key", "x-zc-environment",
    "x-zc-admin-cred-type", "x-zc-admin-cred-token", "x-zc-user-cred-type", "x-zc-user-cred-token", "x-zc-user-type",
}
_USER_HEADERS = {"x-zc-user-cred-type", "x-zc-user-cred-token", "x-zc-cookie", "x-zc-user-type"}


class CatalystGateway:
    def __init__(self, headers: dict[str, str]):
        self._headers = headers

    @contextmanager
    def app(self, scope: Literal["admin", "user"]) -> Iterator[zcatalyst_sdk.CatalystApp]:
        """Yield an SDK app. Use it only inside the block, on the same thread."""
        thread = threading.current_thread()
        previous = getattr(thread, _THREAD_STORE, None)
        setattr(thread, _THREAD_STORE, {})
        headers = self._headers
        if scope == "admin":
            # The SDK insists on some user credential even when only the admin one is
            # used. A placeholder lets public pages work and keeps the caller out of it.
            headers = {k: v for k, v in headers.items() if k.lower() not in _USER_HEADERS}
            headers.update({"x-zc-user-cred-type": "token", "x-zc-user-cred-token": "unused"})
        try:
            yield zcatalyst_sdk.initialize(scope=scope, req=SimpleNamespace(headers=headers))
        finally:
            zcatalyst_sdk._app_collection.pop(f"[DEFAULT]_{threading.get_ident()}", None)
            if previous is None:
                delattr(thread, _THREAD_STORE)
            else:
                setattr(thread, _THREAD_STORE, previous)


def get_gateway(request: Request) -> CatalystGateway:
    names = [k.decode("latin-1").lower() for k, _ in request.headers.raw]
    platform = [n for n in names if n.startswith("x-zc-")]
    if len(platform) != len(set(platform)):
        raise ApiError(400, "invalid_headers", "The request could not be processed.")
    return CatalystGateway({k: v for k, v in request.headers.items() if k in _PLATFORM_HEADERS})
