import pytest

from app.auth.identity import Identity
from app.errors import ApiError
from app.permissions.policy import Actor, Grant, load_event
from app.repositories.memory import MemoryStore
from app.repositories.store import DuplicateValue, build_order, build_where
from app.services import status


def make_event(store, **changes):
    return store.insert("Events", {
        "title": "Sample", "department_id": 1, "category": "workshop", "publication_status": "draft",
        "cancelled": False, "starts_at": 1000, "ends_at": 2000, "reg_opens_at": 100, "reg_closes_at": 900,
        "capacity": 2, "participation": "individual", "featured": False, "certificate_enabled": False, **changes,
    })


def actor(role, department=None, uid="9"):
    return Actor(Identity(uid, "s@rmkcet.ac.in", "S", "", True), (Grant(role, department),))


@pytest.mark.parametrize("value", ["x' OR '1'='1", "a\\", 'a"b', "a;b", "a\nb"])
def test_filter_text_cannot_break_out(value):
    with pytest.raises(ValueError):
        build_where("Departments", [("code", "=", value)])


def test_unknown_names_are_refused():
    for call in (lambda: build_where("Departments", [("x", "=", 1)]), lambda: build_order("Departments", "name; DROP")):
        with pytest.raises(ValueError):
            call()


def test_unique_columns_hold_in_memory():
    store = MemoryStore()
    store.insert("Departments", {"code": "CSE", "name": "CSE", "active": True})
    with pytest.raises(DuplicateValue):
        store.insert("Departments", {"code": "CSE", "name": "Other", "active": True})


def test_event_access_by_role():
    store = MemoryStore()
    event = make_event(store)
    assert load_event(actor("department_admin", 1), store, event["id"], "publish")
    assert load_event(actor("super_admin"), store, event["id"], "publish")
    for outsider in (actor("department_admin", 2), actor("coordinator", 1)):
        with pytest.raises(ApiError) as err:
            load_event(outsider, store, event["id"], "view")
        assert err.value.status == 404
    store.insert("EventCoordinators", {"assignment_key": f"{event['id']}:9", "event_id": event["id"], "user_id": "9"})
    assert load_event(actor("coordinator", 1), store, event["id"], "attendance")
    with pytest.raises(ApiError):  # assigned, but coordinates another department
        load_event(actor("coordinator", 2), store, event["id"], "view")
    with pytest.raises(ApiError) as err:
        load_event(actor("coordinator", 1), store, event["id"], "publish")
    assert err.value.status == 403


def test_status_boundaries():
    event = make_event(MemoryStore(), publication_status="published")
    assert [status.timing(event, t) for t in (999, 1000, 1999, 2000)] == ["upcoming", "ongoing", "ongoing", "completed"]
    assert [status.registration(event, 0, t) for t in (99, 100, 899, 900)] == ["not_yet_open", "open", "open", "closed"]
    assert status.registration(event, 2, 500) == "full"
    assert status.registration({**event, "cancelled": True}, 0, 500) == "closed"


def test_oversized_uploads_are_refused_before_they_are_read():
    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).post("/api/v1/admin/events/1/media", content=b"x", headers={"Content-Length": "99999999"})
    assert (r.status_code, r.json()["error"]["code"]) == (413, "too_large")
