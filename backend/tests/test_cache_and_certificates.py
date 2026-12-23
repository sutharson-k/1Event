import json
import time

import pytest

from app.auth.identity import current_student
from app.main import app
from app.repositories.cache import MAX_CHARS, PublicCache
from app.repositories.memory import MemoryStore
from app.repositories.storage import MemoryStorage, get_storage
from app.repositories.store import get_store
from fastapi.testclient import TestClient
from helpers_b import who


class FakeCache(PublicCache):
    def __init__(self, broken=False):
        self.values, self.broken = {}, broken

    def _read(self, key):
        if self.broken:
            raise RuntimeError("down")
        return self.values.get(key)

    def _write(self, key, value):
        if self.broken:
            raise RuntimeError("down")
        self.values[key] = value


def counting():
    calls = []
    return calls, lambda: calls.append(1) or {"n": len(calls)}


def test_second_read_is_served_from_cache():
    cache, (calls, make) = FakeCache(), counting()
    assert cache.get_or_make("home", 30, make) == cache.get_or_make("home", 30, make) == {"n": 1}


def test_old_or_damaged_values_are_remade():
    cache, (calls, make) = FakeCache(), counting()
    cache.values["home"] = json.dumps({"at": time.time() - 31, "data": {"n": "old"}})
    assert cache.get_or_make("home", 30, make) == {"n": 1}
    cache.values["home"] = "not json"
    assert cache.get_or_make("home", 30, make) == {"n": 2}


def test_cache_outage_does_not_break_the_page():
    calls, make = counting()
    assert FakeCache(broken=True).get_or_make("home", 30, make) == {"n": 1}


def test_large_answers_are_not_stored():
    cache = FakeCache()
    cache.get_or_make("home", 30, lambda: {"x": "a" * MAX_CHARS})
    assert cache.values == {}


@pytest.fixture
def certificate():
    store = MemoryStore()
    row = store.insert("Certificates", {"certificate_code": "C1", "registration_code": "R1", "user_id": "1", "event_id": 5,
                                        "object_key": "certificates/5/C1.pdf", "status": "issued", "issued_at": 1})
    app.dependency_overrides.update({get_store: lambda: store, get_storage: MemoryStorage})

    def fetch(uid):
        app.dependency_overrides[current_student] = lambda: who(uid)
        return TestClient(app).get(f"/api/v1/me/certificates/{row['id']}/file")
    yield store, row, fetch
    app.dependency_overrides.clear()


def test_owner_gets_a_short_lived_link(certificate):
    answer = certificate[2](1)
    assert answer.json() == {"url": "https://storage.test/certificates/5/C1.pdf?expires=120"}
    assert answer.headers["cache-control"] == "no-store"


def test_other_students_cannot_get_it(certificate):
    assert certificate[2](2).status_code == 404


def test_pending_certificate_has_no_file(certificate):
    store, row, fetch = certificate
    store.update("Certificates", row["id"], {"status": "pending"})
    assert fetch(1).status_code == 404
