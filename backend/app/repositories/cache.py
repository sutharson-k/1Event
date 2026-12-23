"""Catalyst Cache for slow public reads. The cache is never needed: any failure means "work it out again"."""
import json
import logging
import time
from typing import Callable

from fastapi import Depends

from app.catalyst.gateway import CatalystGateway, get_gateway

log = logging.getLogger("eventhub")
MAX_CHARS = 15_000  # longer values are not cached


class PublicCache:
    """Only for answers that are the same for every visitor."""

    def __init__(self, gateway: CatalystGateway):
        self._gateway = gateway

    def _read(self, key: str) -> str | None:
        with self._gateway.app("admin") as app:
            return app.cache().segment().get_value(key)

    def _write(self, key: str, value: str) -> None:
        with self._gateway.app("admin") as app:
            app.cache().segment().put(key, value, 1)  # hours; the shorter limit is in the value

    def get_or_make(self, key: str, seconds: int, make: Callable[[], dict]) -> dict:
        try:
            saved = json.loads(self._read(key) or "{}")
            if 0 <= time.time() - saved.get("at", 0) < seconds:
                return saved["data"]
        except Exception as err:
            log.warning("cache read failed key=%s error=%s", key, type(err).__name__)
        data = make()
        try:
            text = json.dumps({"at": time.time(), "data": data})
            if len(text) <= MAX_CHARS:
                self._write(key, text)
        except Exception as err:
            log.warning("cache write failed key=%s error=%s", key, type(err).__name__)
        return data


def get_cache(gateway: CatalystGateway = Depends(get_gateway)) -> PublicCache:
    return PublicCache(gateway)
