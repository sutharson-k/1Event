import json

import pytest
from helpers_a import ADMIN1, ADMIN2, COORD, HOUR, OTHER_COORD, SUPER, w  # noqa: F401


def audits(w, action):
    return w.store.find("AuditLogs", [("action", "=", action)])


def test_department_admin_creates_and_publishes(w):
    event = w.call(ADMIN1, "POST", "/admin/events", 201, json=w.body(meetingLink="https://meet.test/x", contact="9876543210"))
    assert event["publicationStatus"] == "draft" and "publish" in event["allowed"] and event["meetingLink"]
    w.call(None, "GET", f"/events/{event['id']}", 404)
    assert w.call(ADMIN1, "POST", f"/admin/events/{event['id']}/publish")["publicationStatus"] == "published"
    assert w.call(None, "GET", f"/events/{event['id']}")["meetingLink"] is None
    assert audits(w, "event.created") and audits(w, "event.published")
    assert "9876543210" not in json.dumps(w.store.find("AuditLogs"))


def test_creating_needs_a_grant_in_the_department(w):
    w.call(ADMIN2, "POST", "/admin/events", 403, json=w.body())
    w.call(COORD, "POST", "/admin/events", 403, json=w.body(departmentId=w.d2))
    w.call(COORD, "POST", "/admin/events", 403, json=w.body(featured=True))
    w.call(SUPER, "POST", "/admin/events", 422, json=w.body(departmentId="99"))


def test_coordinator_flow(w):
    event = w.call(COORD, "POST", "/admin/events", 201, json=w.body())
    path = f"/admin/events/{event['id']}"
    assert event["coordinatorIds"] == [COORD] and "publish" not in event["allowed"] and "edit" in event["allowed"]
    for step in ("publish", "archive"):
        w.call(COORD, "POST", f"{path}/{step}", 403)
    assert w.call(COORD, "POST", f"{path}/submit")["publicationStatus"] == "pending_approval"
    w.call(COORD, "PATCH", path, 403, json={"title": "X"})
    w.call(COORD, "POST", f"{path}/reject", 403, json={"reviewNote": "no"})
    w.call(ADMIN1, "POST", f"{path}/reject", 422, json={"reviewNote": " "})
    assert w.call(ADMIN1, "POST", f"{path}/reject", json={"reviewNote": "Add a venue"})["reviewNote"] == "Add a venue"
    assert w.call(COORD, "PATCH", path, json={"venue": "Hall 1"})["venue"] == "Hall 1"
    w.call(COORD, "POST", f"{path}/submit")
    w.call(ADMIN1, "POST", f"{path}/publish")
    w.call(COORD, "PATCH", path, 403, json={"title": "X"})


@pytest.mark.parametrize("user", [ADMIN2, OTHER_COORD])
def test_outsiders_cannot_reach_an_event_by_id(w, user):
    event = w.event(publication_status="draft", assigned=[COORD])
    path = f"/admin/events/{event}"
    w.call(user, "GET", path, 404)
    w.call(user, "PATCH", path, 404, json={"title": "X"})
    for step in ("submit", "publish", "cancel", "archive"):
        w.call(user, "POST", f"{path}/{step}", 404)
    w.call(user, "POST", f"{path}/reject", 404, json={"reviewNote": "x"})
    w.call(user, "PUT", f"{path}/coordinators", 404, json={"userIds": []})
    w.upload(user, event, status=404)
    assert w.call(user, "GET", "/admin/events")["total"] == 0


def test_lists_match_access(w):
    mine, other = w.event(assigned=[COORD]), w.event(department_id=w.d2, publication_status="draft")
    assert [e["id"] for e in w.call(COORD, "GET", "/admin/events")["items"]] == [mine]
    assert [e["id"] for e in w.call(ADMIN2, "GET", "/admin/events")["items"]] == [other]
    assert w.call(SUPER, "GET", "/admin/events")["total"] == 2
    assert w.call(SUPER, "GET", "/admin/events?status=draft")["total"] == 1
    assert w.call(ADMIN1, "GET", f"/admin/events?departmentId={w.d2}")["total"] == 0


@pytest.mark.parametrize("change,field", [
    (lambda b: {"endsAt": b["startsAt"]}, "endsAt"),
    (lambda b: {"regClosesAt": b["regOpensAt"]}, "regClosesAt"),
    (lambda b: {"regClosesAt": b["endsAt"] + 1}, "regClosesAt"),
    (lambda b: {"capacity": 0}, "capacity"),
    (lambda b: {"category": "party"}, "category"),
    (lambda b: {"title": "  "}, "title"),
    (lambda b: {"meetingLink": "javascript:alert(1)"}, "meetingLink"),
    (lambda b: {"participation": "team"}, "teamMin"),
    (lambda b: {"participation": "team", "teamMin": 4, "teamMax": 3}, "teamMax"),
    (lambda b: {"participation": "team", "teamMin": 2, "teamMax": 11}, "teamMax"),
    (lambda b: {"eligibility": {"departmentIds": ["99"], "years": []}}, "eligibility"),
])
def test_validation_names_the_field(w, change, field):
    body = w.body()
    error = w.call(ADMIN1, "POST", "/admin/events", 422, json={**body, **change(body)})["error"]
    assert error["fields"][0]["field"].startswith(field)
    assert w.store.count("Events") == 0


def test_patch_checks_the_resulting_event(w):
    event = w.event()
    path = f"/admin/events/{event}"
    row = w.store.get("Events", event)
    w.call(ADMIN1, "PATCH", path, 422, json={"startsAt": row["ends_at"] + 1})
    w.call(ADMIN1, "PATCH", path, 422, json={"title": None})
    done = w.call(ADMIN1, "PATCH", path, json={"participation": "team", "teamMin": 2, "teamMax": 4, "venue": None})
    assert (done["teamMin"], done["teamMax"], done["venue"]) == (2, 4, None)
    w.call(ADMIN1, "PATCH", path, json={"participation": "individual"})
    assert w.store.get("Events", event)["team_max"] is None


def test_capacity_cannot_drop_below_registrations(w):
    event = w.event(capacity=10)
    path = f"/admin/events/{event}"
    w.register(event, 1), w.register(event, 9), w.register(event, 10)
    w.call(ADMIN1, "PATCH", path, 422, json={"capacity": 2})
    assert w.call(ADMIN1, "PATCH", path, json={"capacity": 3})["seatsLeft"] == 0


def test_capacity_is_restored_if_someone_registers_during_the_change(w):
    event = w.event(capacity=3)
    w.register(event, 1)
    update = w.store.update

    def racing(table, row_id, values):
        row = update(table, row_id, values)
        if values.get("capacity") == 1:
            w.register(event, 2)
        return row

    w.store.update = racing
    w.call(ADMIN1, "PATCH", f"/admin/events/{event}", 422, json={"capacity": 1})
    assert w.store.get("Events", event)["capacity"] == 3


def test_moving_departments_needs_both(w):
    event = w.event(assigned=[COORD])
    w.call(ADMIN1, "PATCH", f"/admin/events/{event}", 403, json={"departmentId": w.d2})
    draft = w.event(publication_status="draft", assigned=[COORD])
    w.call(COORD, "PATCH", f"/admin/events/{draft}", 403, json={"departmentId": w.d2})
    moved = w.call(SUPER, "PATCH", f"/admin/events/{event}", json={"departmentId": w.d2})
    assert moved["department"]["id"] == w.d2 and moved["coordinatorIds"] == []
    w.call(COORD, "GET", f"/admin/events/{event}", 404)


def test_admin_who_only_coordinates_the_target_department_cannot_move_into_it(w):
    w.grant(ADMIN1, "coordinator", w.d2)
    w.call(ADMIN1, "PATCH", f"/admin/events/{w.event()}", 403, json={"departmentId": w.d2})


def test_only_managers_feature_events(w):
    draft = w.event(publication_status="draft", assigned=[COORD])
    w.call(COORD, "PATCH", f"/admin/events/{draft}", 403, json={"featured": True})
    assert w.call(COORD, "PATCH", f"/admin/events/{draft}", json={"featured": False, "title": "New"})["title"] == "New"


def test_wrong_transitions_are_refused(w):
    cases = {"published": ["submit", "publish"], "pending_approval": ["submit", "cancel"], "archived": ["submit", "publish", "cancel", "archive"],
             "draft": ["cancel"]}
    for status, steps in cases.items():
        event = w.event(publication_status=status)
        for step in steps:
            w.call(ADMIN1, "POST", f"/admin/events/{event}/{step}", 409)
    w.call(ADMIN1, "POST", f"/admin/events/{w.event(publication_status='draft')}/reject", 409, json={"reviewNote": "x"})


def test_cancel_then_archive_keeps_the_event(w):
    event = w.event()
    w.register(event, 1, user="77")
    path = f"/admin/events/{event}"
    w.call(ADMIN1, "POST", f"{path}/archive", 409)
    assert w.call(ADMIN1, "POST", f"{path}/cancel")["timing"] == "cancelled"
    assert w.store.count("Notifications", [("user_id", "=", "77")]) == 1
    w.call(ADMIN1, "POST", f"{path}/cancel", 409)
    w.call(ADMIN1, "PATCH", path, 409, json={"title": "X"})
    assert w.call(ADMIN1, "POST", f"{path}/archive")["publicationStatus"] == "archived"
    assert w.store.get("Events", event) and w.store.count("Registrations") == 1
    w.call(ADMIN1, "POST", f"/admin/events/{w.past_event()}/cancel", 409)


def test_coordinators_must_belong_to_the_department(w):
    path = f"/admin/events/{w.event()}/coordinators"
    w.call(ADMIN1, "PUT", path, 422, json={"userIds": [ADMIN2]})
    assert w.call(ADMIN1, "PUT", path, json={"userIds": [COORD, OTHER_COORD]})["coordinatorIds"] == [COORD, OTHER_COORD]
    w.call(COORD, "PUT", path, 403, json={"userIds": [COORD]})
    assert w.call(ADMIN1, "PUT", path, json={"userIds": [OTHER_COORD]})["coordinatorIds"] == [OTHER_COORD]
