"""Object storage. Services depend on `Storage`; tests use `MemoryStorage`."""
import os
from contextlib import contextmanager
from typing import Protocol

from fastapi import Depends
from zcatalyst_sdk.exceptions import CatalystError

from app.catalyst.gateway import CatalystGateway, get_gateway
from app.errors import ApiError


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def signed_url(self, key: str, seconds: int = 300) -> str: ...
    def delete(self, key: str) -> None: ...


class CatalystStorage:
    def __init__(self, gateway: CatalystGateway, bucket: str | None):
        self._gateway, self._name = gateway, bucket

    @contextmanager
    def _bucket(self):
        unavailable = ApiError(503, "storage_unavailable", "Files are unavailable right now. Try again shortly.")
        if not self._name:
            raise unavailable
        try:
            with self._gateway.app("admin") as app:
                yield app.stratus().bucket(self._name)
        except CatalystError as err:
            raise unavailable from err

    def put(self, key, data, content_type):
        with self._bucket() as bucket:
            bucket.put_object(key, data, {"content_type": content_type})

    def signed_url(self, key, seconds=300):
        with self._bucket() as bucket:
            return bucket.generate_presigned_url(key, "GET", expiry_in_sec=str(seconds))["signature"]

    def delete(self, key):
        with self._bucket() as bucket:
            bucket.delete_object(key)


class MemoryStorage:
    def __init__(self):
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key, data, content_type):
        self.objects[key] = (data, content_type)

    def signed_url(self, key, seconds=300):
        return f"https://storage.test/{key}?expires={seconds}"

    def delete(self, key):
        self.objects.pop(key, None)


def get_storage(gateway: CatalystGateway = Depends(get_gateway)) -> Storage:
    return CatalystStorage(gateway, os.getenv("STRATUS_BUCKET"))
