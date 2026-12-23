import csv
import io
import json

import pytest

from app.repositories.memory import MemoryStore
from app.services import audit, registration
from app.services.attendance import safe_cell
from tests.helpers_b import HOUR, Api, department, event, fake_cards, grant, join, student_row

ADMIN, OTHER_ADMIN, COORD, LOOSE_COORD, SUPER = 101, 102, 103, 104, 105


@pytest.fixture(autouse=True)
def cards(monkeypatch):
    monkeypatch.setattr(registration, "_cards", fake_cards)


@pytest.fixture
def world():
    store = MemoryStore()
    cse, ece = department(store), department(store, "ECE")
    ev = event(store, cse)
    grant(store, ADMIN, "department_admin", cse)
    grant(store, OTHER_ADMIN, "department_admin", ece)
    grant(store, COORD, "coordinator", cse)
    grant(store, LOOSE_COORD, "coordinator", cse)
    grant(store, SUPER, "super_admin")
    store.insert("EventCoordinators", {"assignment_key": f"{ev['id']}:{COORD}", "event_id": ev["id"], "user_id": str(COORD)})
    for uid in (1, 2, 3):
        student_row(store, uid, cse, study_year=uid)
    return store, ev, cse, ece, Api(store)


TEXT = {"key": "why", "type": "long_text", "label": "=Why?", "required": True}


def test_access(world):
    store, ev, cse, ece, api = world
    code = join(store, 1, ev)["registration_code"]
    store.update("Events", ev["id"], {"starts_at": audit.now_ms() + HOUR // 2})
    base = f"/admin/events/{ev['id']}"
    calls = [("GET", "/form", None), ("PUT", "/form", {"fields": []}), ("POST", "/form/publish", None), ("GET", "/registrations", None),
             ("GET", "/registrations.csv", None), ("PUT", "/attendance", {"marks": [{"registrationCode": code, "status": "present"}]})]
    for method, path, body in calls:
        assert api(1, method, base + path, json=body).status_code == 403
        for outsider in (OTHER_ADMIN, LOOSE_COORD):
            assert api(outsider, method, base + path, json=body).status_code == 404, path
        assert api(ADMIN, method, base + path, json=body).status_code == 200, path
        # The event is published, so its coordinator may run it but not change its form.
        expected = 403 if (method, path) in (("PUT", "/form"), ("POST", "/form/publish")) else 200
        assert api(COORD, method, base + path, json=body).status_code == expected, path
    assert api(ADMIN, "GET", "/admin/events/abc/form").status_code == 422


def test_forms(world):
    store, ev, *_, api = world
    base = f"/admin/events/{ev['id']}/form"

    def put(*fields):
        return api(ADMIN, "PUT", base, json={"fields": list(fields)}).status_code
    radio = {"key": "size", "type": "radio", "label": "Size"}
    assert api(ADMIN, "POST", f"{base}/publish").status_code == 409
    for bad in ([TEXT, TEXT], [radio], [{**radio, "options": ["S", "S"]}], [{**TEXT, "key": "1 x"}],
                [{**TEXT, "key": f"k{i}"} for i in range(51)], [{**TEXT, "key": f"k{i}", "help": "x" * 490} for i in range(25)]):
        assert put(*bad) == 422
    fields = [
        TEXT, {**radio, "options": ["S", "M"], "required": True}, {"key": "n", "type": "number", "label": "N", "min": 1, "max": 5},
        {"key": "days", "type": "checkbox", "label": "Days", "options": ["Mon", "Tue"]}, {"key": "veg", "type": "checkbox", "label": "Veg"},
        {"key": "dob", "type": "date", "label": "Date"}, {"key": "ok", "type": "consent", "label": "I agree", "required": True}]
    assert put(*fields) == 200
    assert api(1, "GET", f"/events/{ev['id']}/form").json()["versionId"] is None  # a draft is not public
    first = api(ADMIN, "POST", f"{base}/publish").json()
    assert first["versionId"] and not first["hasUnpublishedChanges"]
    assert api(ADMIN, "POST", f"{base}/publish").json()["versionId"] == first["versionId"]

    good = {"why": "x", "size": "S", "n": 3, "days": ["Mon"], "veg": False, "dob": "2026-01-31", "ok": True}

    def answer(version=first["versionId"], uid=1, **changes):
        answers = {k: v for k, v in {**good, **changes}.items() if v != "drop"}
        return api(uid, "POST", f"/events/{ev['id']}/registrations", json={"formVersionId": version, "answers": answers},
                   headers={"Idempotency-Key": f"form-test-{uid}"})
    for changes in ({"why": "drop"}, {"why": "  "}, {"size": "XL"}, {"n": 9}, {"n": True}, {"n": "3"}, {"days": ["Sun"]}, {"days": [["Mon"]]},
                    {"veg": "yes"}, {"dob": "31/01/2026"}, {"ok": False}, {"extra": 1}, {"why": 5}):
        bad = answer(**changes)
        assert bad.status_code == 422 and bad.json()["error"]["fields"][0]["field"] == f"answers.{next(iter(changes))}", changes
    assert not store.find("FormResponses") and not store.find("Registrations")
    assert answer().status_code == 201

    assert put({**TEXT, "type": "number"}) == 200
    assert api(ADMIN, "POST", f"{base}/publish").status_code == 422  # a published key keeps its type
    assert put({**TEXT, "label": "Why now?"}) == 200
    second = api(ADMIN, "POST", f"{base}/publish").json()
    assert second["versionNumber"] == 2
    assert json.loads(store.get("FormVersions", first["versionId"])["fields_json"])[0]["label"] == "=Why?"
    assert answer(uid=2).json()["error"]["code"] == "form_changed"
    assert put() == 200
    assert api(ADMIN, "POST", f"{base}/publish").json()["versionId"] is None
    assert store.find("AuditLogs", [("action", "=", "form.publish")])


def test_roster_and_csv(world):
    store, ev, *_, api = world
    base = f"/admin/events/{ev['id']}"
    api(ADMIN, "PUT", f"{base}/form", json={"fields": [TEXT]})
    version = api(ADMIN, "POST", f"{base}/form/publish").json()["versionId"]
    store.update("UserProfiles", store.one("UserProfiles", [("user_id", "=", "1")])["id"], {"mobile": "9876543210"})
    join(store, 1, ev, version=version, answers={"why": '=HYPERLINK("x")'})
    join(store, 2, ev, version=version, answers={"why": 'a "quoted",\nline'})
    listed = api(ADMIN, "GET", f"{base}/registrations?pageSize=1")
    assert listed.json()["total"] == 2 and len(listed.json()["items"]) == 1
    assert listed.json()["items"][0]["student"]["department"] == "CSE" and "9876543210" not in listed.text
    response = api(ADMIN, "GET", f"{base}/registrations.csv")
    assert response.headers["content-type"].startswith("text/csv") and "9876543210" not in response.text
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"), newline="")))
    assert len(rows) == 3 and rows[0][-1] == "'=Why?"
    assert {r[-1] for r in rows[1:]} == {'\'=HYPERLINK("x")', 'a "quoted",\nline'}
    assert store.count("AuditLogs", [("action", "=", "registrations.export")]) == 1


@pytest.mark.parametrize("value,safe", [
    ("=1", "'=1"), ("+1", "'+1"), ("-1", "'-1"), ("@x", "'@x"), ("\tx", "'\tx"), ("\rx", "'\rx"), ("  =1", "'  =1"), ("  \tx", "'  \tx"),
    ("a=1", "a=1"), ("", ""), (None, ""), (True, "Yes"), (["=a", "b"], "'=a; b"), (-5, "'-5")])
def test_formulas_are_neutralized(value, safe):
    assert safe_cell(value) == safe


def test_attendance(world):
    store, ev, cse, _, api = world
    row, gone, elsewhere = join(store, 1, ev), join(store, 2, ev), join(store, 1, event(store, cse))
    from app.services.registration import cancel
    from tests.helpers_b import who
    cancel(store, who(2), gone["id"])

    def put(status="present", *codes):
        return api(COORD, "PUT", f"/admin/events/{ev['id']}/attendance", json={
            "marks": [{"registrationCode": c, "status": status} for c in codes or (row["registration_code"],)]})
    assert put().status_code == 409
    store.update("Events", ev["id"], {"starts_at": audit.now_ms() + HOUR - 1000})
    for bad in (gone, elsewhere):
        assert put("present", row["registration_code"], bad["registration_code"]).status_code == 422
    assert not store.find("Attendance")
    assert put().status_code == put("absent").status_code == put("absent").status_code == 200
    marks = store.find("Attendance")
    assert [m["status"] for m in marks] == ["absent"] and marks[0]["marked_by"] == str(COORD)
    assert store.count("AuditLogs", [("action", "=", "attendance.mark")]) == 2
    assert api(1, "GET", "/me/registrations").json()["items"]
    assert api(1, "POST", f"/me/registrations/{row['id']}/cancel").json()["error"]["code"] == "attendance_marked"


def test_reports(world):
    store, ev, cse, ece, api = world
    done = event(store, cse, title="Done")
    rows = [join(store, u, done) for u in (1, 2)]
    join(store, 3, ev)
    event(store, ece, title="Other")
    event(store, cse, publication_status="draft")
    now = audit.now_ms()
    store.update("Events", done["id"], {"starts_at": now - 3 * HOUR, "ends_at": now - HOUR})
    store.insert("Attendance", {"registration_code": rows[0]["registration_code"], "event_id": done["id"], "user_id": "1", "status": "present"})

    url = "/admin/reports/summary"
    response = api(ADMIN, "GET", url)
    report = response.json()
    assert report["totals"] == {"events": 2, "cancelledEvents": 0, "registrations": 3, "attended": 1, "capacity": 20,
                                "capacityUse": 0.15, "conversion": 0.5, "cancelledRegistrations": 0}
    assert report["attendance"] == {"present": 1, "absent": 0, "unmarked": 2}
    assert [d["code"] for d in report["byDepartment"]] == ["CSE"] and sum(m["events"] for m in report["byMonth"]) == 2
    assert report["byYear"] == [{"studyYear": y, "registrations": 1} for y in (1, 2, 3)]
    assert report["popularEvents"][0]["title"] == "Done" and "@" not in response.text
    assert api(ADMIN, "GET", f"{url}?departmentId={ece}").status_code == 403
    assert api(COORD, "GET", url).status_code == 403
    assert api(SUPER, "GET", url).json()["totals"]["events"] == 3
    assert api(SUPER, "GET", f"{url}?departmentId={ece}").json()["totals"]["events"] == 1
    assert api(OTHER_ADMIN, "GET", url).json()["totals"]["registrations"] == 0
    assert api(ADMIN, "GET", "/admin/notifications").json()["total"] == 0
