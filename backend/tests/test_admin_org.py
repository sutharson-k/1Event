import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from helpers_a import ADMIN1, ADMIN2, COORD, HOUR, SUPER, w  # noqa: F401
from zcatalyst_sdk.exceptions import CatalystAPIError

from app.errors import ApiError
from app.services.org import CatalystInviter


def person(role="coordinator", department=None, email="New.Person@rmkcet.ac.in"):
    return {"email": email, "firstName": "New", "lastName": "Person", "role": role, "departmentId": department}


def test_me(w):
    assert w.call(ADMIN1, "GET", "/admin/me") == {"email": "u2@rmkcet.ac.in", "name": "User 2", "role": "department_admin", "departmentIds": [w.d1]}
    assert w.call(SUPER, "GET", "/admin/me")["departmentIds"] == []


def test_who_may_add_staff(w):
    w.call(COORD, "POST", "/admin/staff", 403, json=person(department=w.d1))
    w.call(COORD, "GET", "/admin/staff", 403)
    w.call(ADMIN1, "POST", "/admin/staff", 403, json=person(department=w.d2))
    for role, department in (("department_admin", w.d1), ("super_admin", None)):
        w.call(ADMIN1, "POST", "/admin/staff", 403, json=person(role, department))
    assert w.inviter.sent == []
    added = w.call(ADMIN1, "POST", "/admin/staff", 201, json=person(department=w.d1))
    assert added["email"] == "new.person@rmkcet.ac.in" and added["active"] and w.inviter.sent == [added["email"]]
    w.call(SUPER, "POST", "/admin/staff", 201, json=person("department_admin", w.d2))
    assert len(w.inviter.sent) == 1, "someone already known is not invited again"
    w.call(SUPER, "POST", "/admin/staff", 409, json=person("department_admin", w.d2))
    assert "rmkcet" not in json.dumps(w.store.find("AuditLogs"))


def test_staff_input_is_checked(w):
    w.call(SUPER, "POST", "/admin/staff", 422, json=person("super_admin", w.d1))
    w.call(SUPER, "POST", "/admin/staff", 422, json=person("department_admin", None))
    w.call(SUPER, "POST", "/admin/staff", 422, json=person("coordinator", "999"))
    w.call(SUPER, "POST", "/admin/staff", 422, json=person(department=w.d1, email="a'b@rmkcet.ac.in"))
    w.call(ADMIN1, "POST", "/admin/staff", 409, json=person(department=w.d1, email="U2@rmkcet.ac.in"))


def test_staff_list_scope(w):
    assert w.call(SUPER, "GET", "/admin/staff")["total"] == 5
    assert {s["departmentId"] for s in w.call(ADMIN1, "GET", "/admin/staff")["items"]} == {w.d1}


def test_who_may_deactivate(w):
    coordinator, admin = f"/admin/staff/{w.grants[COORD]}", f"/admin/staff/{w.grants[ADMIN1]}"
    w.call(ADMIN2, "PATCH", coordinator, 404, json={"active": False})
    w.call(ADMIN1, "PATCH", admin, 403, json={"active": False})
    w.call(COORD, "PATCH", coordinator, 403, json={"active": False})
    assert w.call(COORD, "GET", "/admin/me")
    assert w.call(ADMIN1, "PATCH", coordinator, json={"active": False})["active"] is False
    w.call(COORD, "GET", "/admin/me", 403)
    w.call(ADMIN1, "PATCH", coordinator, json={"active": True})
    assert w.call(COORD, "GET", "/admin/me")


def test_deactivated_coordinator_loses_that_departments_events_only(w):
    w.grant(COORD, "coordinator", w.d2)
    one, two = w.event(assigned=[COORD]), w.event(assigned=[COORD], department_id=w.d2)
    w.call(ADMIN1, "PATCH", f"/admin/staff/{w.grants[COORD]}", json={"active": False})
    w.call(COORD, "GET", f"/admin/events/{one}", 404)
    w.call(COORD, "GET", f"/admin/events/{two}")


def test_own_grant_and_last_super_admin(w):
    own = f"/admin/staff/{w.grants[SUPER]}"
    w.call(SUPER, "PATCH", own, 409, json={"active": False})
    second = w.grant("50", "super_admin")
    w.call("50", "PATCH", own, json={"active": False})
    w.call(SUPER, "GET", "/admin/me", 403)
    # An admin whose own grant ends mid-request must not be able to remove the last one.
    from app.auth.identity import Identity
    from app.permissions.policy import Actor, Grant
    from app.services import org
    ghost = Actor(Identity("99", "g@rmkcet.ac.in", "", "", True), (Grant("super_admin", None),))
    with pytest.raises(ApiError) as err:
        org.set_staff_active(w.store, ghost, second, False)
    assert err.value.code == "last_super_admin" and w.store.get("RoleAssignments", second)["active"]


def test_departments_are_super_admin_only(w):
    w.call(ADMIN1, "POST", "/admin/departments", 403, json={"code": "IT", "name": "IT"})
    made = w.call(SUPER, "POST", "/admin/departments", 201, json={"code": "it", "name": "Information Technology"})
    assert made["code"] == "IT" and made["active"]
    w.call(SUPER, "POST", "/admin/departments", 409, json={"code": "IT", "name": "Other"})
    path = f"/admin/departments/{made['id']}"
    w.call(ADMIN1, "PATCH", path, 403, json={"name": "X"})
    w.call(SUPER, "PATCH", path, 422, json={"name": None})
    assert w.call(SUPER, "PATCH", path, json={"active": False})["active"] is False
    w.call(None, "GET", f"/departments/{made['id']}", 404)
    w.call(SUPER, "PATCH", "/admin/departments/999", 404, json={"name": "X"})


def test_settings(w):
    body = {"items": [{"key": "collegeName", "value": "RMKCET", "isPublic": True}, {"key": "note", "value": "x"}]}
    w.call(ADMIN1, "PUT", "/admin/settings", 403, json=body)
    assert w.call(SUPER, "PUT", "/admin/settings", json=body)["total"] == 2
    w.call(SUPER, "PUT", "/admin/settings", json={"items": [{"key": "note", "value": "y"}]})
    assert w.call(SUPER, "GET", "/admin/settings")["items"][1]["value"] == "y"
    assert w.call(None, "GET", "/site") == {"collegeName": "RMKCET"}


def test_audit_is_super_admin_only_and_newest_first(w):
    w.call(ADMIN1, "POST", "/admin/events", 201, json=w.body())
    w.call(SUPER, "POST", "/admin/departments", 201, json={"code": "IT", "name": "IT"})
    w.call(ADMIN1, "GET", "/admin/audit", 403)
    result = w.call(SUPER, "GET", "/admin/audit?pageSize=1")
    assert result["total"] == 2 and len(result["items"]) == 1
    assert {a["action"] for a in w.call(SUPER, "GET", "/admin/audit")["items"]} == {"event.created", "department.created"}


def test_slideshow_configuration(w):
    a, b, done = w.event(), w.event(), w.past_event()
    good, pending = w.photo(done), w.photo(done, "pending")
    w.call(ADMIN1, "PUT", "/admin/slideshows/hero", 403, json={"items": []})
    items = [{"eventId": b, "caption": "First"}, {"eventId": a}]
    saved = w.call(SUPER, "PUT", "/admin/slideshows/hero", json={"autoplay": False, "intervalMs": 4000, "items": items})
    assert [i["eventId"] for i in saved["items"]] == [b, a] and saved["autoplay"] is False
    home = w.call(None, "GET", "/home")["hero"]
    assert [s["event"]["id"] for s in home["slides"]] == [b, a] and home["intervalMs"] == 4000
    saved = w.call(SUPER, "PUT", "/admin/slideshows/hero", json={"items": items[1:]})
    assert [i["eventId"] for i in saved["items"]] == [a] and saved["intervalMs"] == 5000
    for name, bad in (
        ("hero", {"eventId": w.event(publication_status="draft")}), ("hero", {"eventId": done}), ("hero", {"eventId": b, "mediaId": good}),
        ("past", {"eventId": done}), ("past", {"eventId": done, "mediaId": pending}), ("past", {"eventId": a, "mediaId": w.photo(a)}),
        ("hero", {"eventId": b, "visibleFrom": HOUR, "visibleUntil": HOUR}), ("hero", {"eventId": b, "focalX": 1.5}),
    ):
        w.call(SUPER, "PUT", f"/admin/slideshows/{name}", 422, json={"items": [bad]})
    w.call(SUPER, "PUT", "/admin/slideshows/past", json={"items": [{"eventId": done, "mediaId": good}]})
    assert w.call(None, "GET", "/home")["past"]["slides"][0]["photo"]["id"] == good
    for interval in (2999, 15001):
        w.call(SUPER, "PUT", "/admin/slideshows/hero", 422, json={"intervalMs": interval, "items": []})


def test_ended_slides_do_not_block_saving(w):
    event = w.event()
    w.call(SUPER, "PUT", "/admin/slideshows/hero", json={"items": [{"eventId": event}]})
    w.store.update("Events", event, {"cancelled": True})
    w.call(SUPER, "PUT", "/admin/slideshows/hero", json={"items": [{"eventId": event}, {"eventId": w.event()}]})


def inviter(register, users=()):
    @contextmanager
    def app(scope):
        assert scope == "admin"
        yield SimpleNamespace(authentication=lambda: SimpleNamespace(register_user=register, get_all_users=lambda: list(users)))
    return CatalystInviter(SimpleNamespace(app=app))


def test_catalyst_inviter():
    sent = []
    register = lambda config, user: sent.append((config, user)) or {"user_details": {"user_id": 42}}  # noqa: E731
    assert inviter(register).invite("a@b.in", "A", "B") == "42"
    assert sent == [({"platform_type": "web"}, {"first_name": "A", "last_name": "B", "email_id": "a@b.in"})]

    def refuse(config, user):
        raise CatalystAPIError("DUPLICATE", "exists", http_status_code=400)
    assert inviter(refuse, [{"email_id": "A@b.in", "user_id": "7"}]).invite("a@b.in", "A", "") == "7"
    with pytest.raises(ApiError) as err:
        inviter(refuse).invite("a@b.in", "A", "")
    assert err.value.status == 502
