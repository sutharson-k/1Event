import re
import threading
from collections import Counter

import pytest
from fastapi.exceptions import RequestValidationError

from app.errors import ApiError
from app.repositories.memory import MemoryStore
from app.services import audit, notifications, registration
from tests.helpers_b import (HOUR, Api, RacyStore, department, event, grant, join, key, seats, student_row, who, with_form)


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def dept(store):
    return department(store)


def students(store, dept, *uids):
    for uid in uids:
        student_row(store, uid, dept)


def run_all(jobs):
    """Run every job on its own thread from one starting line. Returns results or exceptions."""
    results, line = [None] * len(jobs), threading.Barrier(len(jobs))

    def run(i, job):
        line.wait()
        try:
            results[i] = job()
        except Exception as err:
            results[i] = err
    threads = [threading.Thread(target=run, args=item) for item in enumerate(jobs)]
    [t.start() for t in threads]
    [t.join(30) for t in threads]
    return results


def codes(results):
    return Counter(r.code if isinstance(r, ApiError) else "ok" if isinstance(r, dict) else repr(r) for r in results)


def fails(code, call):
    with pytest.raises(ApiError) as err:
        call()
    assert err.value.code == code
    return err.value


def clean(store, ev):
    """No holds, no answers without a registration, no double seats."""
    assert not seats(store, ev, "pending")
    rows = seats(store, ev)
    assert len({r["user_id"] for r in rows}) == len({r["seat_key"] for r in rows}) == len(rows) <= ev["capacity"]
    known = {r["registration_code"] for r in store.find("Registrations")}
    assert {r["registration_code"] for r in store.find("FormResponses")} <= known


# --- races ---

@pytest.mark.parametrize("_", range(8))
def test_fifty_students_ten_seats(_):
    store = RacyStore()
    dept = department(store)
    ev = event(store, dept)
    version = with_form(store, ev, [{"key": "size", "type": "short_text", "label": "Size", "required": True}])
    students(store, dept, *range(1, 51))
    results = run_all([lambda u=u: join(store, u, ev, version=version, answers={"size": "M"}) for u in range(1, 51)])
    assert codes(results) == {"ok": 10, "event_full": 40}
    clean(store, ev)
    assert len(store.find("FormResponses")) == 10


@pytest.mark.parametrize("same_key", [True, False] * 4)
@pytest.mark.parametrize("capacity", [1, 5])
def test_one_student_twenty_parallel_requests(same_key, capacity):
    store = RacyStore()
    dept = department(store)
    ev = event(store, dept, capacity=capacity)
    students(store, dept, 1)
    results = run_all([lambda: join(store, 1, ev, "one-shared-key" if same_key else None)] * 20)
    assert codes(results) == ({"ok": 20} if same_key else {"ok": 1, "already_registered": 19})
    assert len({r["id"] for r in results if isinstance(r, dict)}) == 1
    clean(store, ev)


@pytest.mark.parametrize("_", range(8))
def test_cancelling_while_others_register(_):
    store = RacyStore()
    dept = department(store)
    ev = event(store, dept)
    students(store, dept, *range(1, 41))
    first = [join(store, u, ev) for u in range(1, 11)]
    results = run_all([lambda r=r: registration.cancel(store, who(r["user_id"]), r["id"]) for r in first]
                      + [lambda u=u: join(store, u, ev) for u in range(11, 41)])
    assert set(codes(results)) <= {"ok", "event_full"}
    clean(store, ev)
    # Every seat that was freed is still usable, and no more than that.
    for uid in range(11, 41):
        if len(seats(store, ev)) < 10 and not registration._by_student(store, ev["id"], str(uid)):
            join(store, uid, ev)
    assert len(seats(store, ev)) == 10


@pytest.mark.parametrize("_", range(6))
def test_teams_racing_fill_every_seat(_):
    store = RacyStore()
    dept = department(store)
    ev = event(store, dept, capacity=9, participation="team", team_min=3, team_max=3)
    students(store, dept, *range(1, 31))
    results = run_all([lambda n=n: join(store, n, ev, team=(f"Team {n}", [n + 10, n + 20])) for n in range(1, 11)])
    assert codes(results) == {"ok": 3, "event_full": 7}
    clean(store, ev)
    assert len(seats(store, ev)) == 9 and len(store.find("Teams")) == 3


@pytest.mark.parametrize("_", range(6))
def test_teams_racing_for_the_same_member(_):
    store = RacyStore()
    dept = department(store)
    ev = event(store, dept, capacity=30, participation="team", team_min=3, team_max=3)
    students(store, dept, *range(1, 12))
    results = run_all([lambda n=n: join(store, n, ev, team=(f"Team {n}", [10, 11] if n % 2 else [11, 10])) for n in range(1, 7)])
    assert sum(isinstance(r, dict) for r in results) == 1
    clean(store, ev)
    assert len(seats(store, ev)) == 3 and len(store.find("Teams")) == 1


@pytest.mark.parametrize("same_key", [True, False] * 3)
def test_one_leader_parallel_requests(same_key):
    store = RacyStore()
    dept = department(store)
    ev = event(store, dept, capacity=3, participation="team", team_min=3, team_max=3)
    students(store, dept, 1, 2, 3)
    results = run_all([lambda: join(store, 1, ev, "one-shared-key" if same_key else None, team=("Alpha", [2, 3]))] * 8)
    assert codes(results)["ok"] == (8 if same_key else 1)
    clean(store, ev)
    assert len(seats(store, ev)) == 3


# --- individual rules ---

def test_repeat_returns_the_original_even_after_cancelling(store, dept):
    ev = event(store, dept)
    students(store, dept, 1)
    row = join(store, 1, ev, "first-key-1")
    assert join(store, 1, ev, "first-key-1")["id"] == row["id"]
    registration.cancel(store, who(1), row["id"])
    again = join(store, 1, ev, "first-key-1")
    assert (again["id"], again["status"]) == (row["id"], "cancelled")
    fresh = join(store, 1, ev)
    assert fresh["id"] != row["id"] and len(seats(store, ev)) == 1
    fails("already_registered", lambda: join(store, 1, ev))


def test_checks_come_before_any_write(store, dept):
    other = department(store, "ECE")
    students(store, dept, 1)
    now = audit.now_ms()
    fails("profile_incomplete", lambda: join(store, 99, event(store, dept)))
    fails("event_not_found", lambda: join(store, 1, event(store, dept, publication_status="draft")))
    fails("registration_not_open", lambda: join(store, 1, event(store, dept, reg_opens_at=now + HOUR)))
    fails("registration_closed", lambda: join(store, 1, event(store, dept, reg_closes_at=now - 1)))
    fails("registration_closed", lambda: join(store, 1, event(store, dept, cancelled=True)))
    fails("not_eligible", lambda: join(store, 1, event(store, dept, eligibility=f'{{"departmentIds":["{other}"],"years":[]}}')))
    fails("not_eligible", lambda: join(store, 1, event(store, dept, eligibility='{"departmentIds":[],"years":[3]}')))
    fails("form_changed", lambda: join(store, 1, event(store, dept), version="5"))
    assert join(store, 1, event(store, dept, eligibility=f'{{"departmentIds":["{dept}"],"years":[2]}}'))
    assert len(store.find("Registrations")) == 1


def test_lowered_capacity_is_respected(store, dept):
    ev = event(store, dept, capacity=4)
    students(store, dept, *range(1, 10))
    rows = [join(store, u, ev) for u in range(1, 5)]
    ev = store.update("Events", ev["id"], {"capacity": 2})
    for row in rows[:2]:
        registration.cancel(store, who(row["user_id"]), row["id"])
    fails("event_full", lambda: join(store, 5, ev))
    registration.cancel(store, who(rows[2]["user_id"]), rows[2]["id"])
    join(store, 6, ev)
    fails("event_full", lambda: join(store, 7, ev))
    assert len(seats(store, ev)) == 2


def test_code_shape(store):
    assert re.fullmatch(r"EVT-[2-9A-HJKMNP-TV-Z]{8}", registration._new_code(store))


def test_notification_failure_does_not_fail_registration(store, dept, monkeypatch):
    students(store, dept, 1)
    monkeypatch.setattr(notifications, "notify", lambda *a: 1 / 0)
    assert join(store, 1, event(store, dept))["status"] == "confirmed"


class Broken(MemoryStore):
    """Fails, or loses the reply, on the nth insert into a table."""
    plan = None

    def insert(self, table, values):
        if self.plan and self.plan[0] == table and (len(self.plan) < 3 or values.get("status") == self.plan[2]):
            mode, self.plan = self.plan[1], None
            if mode == "lost_reply":
                super().insert(table, values)
            raise ConnectionError(mode)
        return super().insert(table, values)


@pytest.mark.parametrize("plan,ok", [
    (("Registrations", "lost_reply", "confirmed"), True), (("Registrations", "refused", "confirmed"), False),
    (("FormResponses", "lost_reply"), False), (("FormResponses", "refused"), False)])
def test_store_failure_around_the_commit(plan, ok):
    store = Broken()
    dept = department(store)
    ev = event(store, dept)
    version = with_form(store, ev, [{"key": "a", "type": "short_text", "label": "A", "required": True}])
    students(store, dept, 1)
    store.plan = plan

    def attempt():
        return join(store, 1, ev, "retry-key-1", version=version, answers={"a": "x"})
    if not ok:
        with pytest.raises((ApiError, ConnectionError)):
            attempt()
        assert not seats(store, ev)
    row = attempt()
    assert store.one("FormResponses", [("registration_code", "=", row["registration_code"])])
    assert len(seats(store, ev)) == 1


# --- teams ---

@pytest.fixture
def team_event(store, dept):
    students(store, dept, *range(1, 9))
    return event(store, dept, participation="team", team_min=2, team_max=3)


def test_team_rules(store, dept, team_event):
    def refused(uid, name, members):
        with pytest.raises(RequestValidationError) as err:
            join(store, uid, team_event, team=(name, members))
        return [e["msg"] for e in err.value.errors()]
    refused(1, "Solo", [])
    refused(1, "Big", [2, 3, 4])
    refused(1, "Me", [1])
    refused(1, "Twice", [2, 2])
    student_row(store, 50, dept, section_name=None)
    row = join(store, 1, team_event, team=("Red  Team", [2, 3]))
    assert {r["user_id"] for r in seats(store, team_event)} == {"1", "2", "3"}
    fails("team_name_taken", lambda: join(store, 4, team_event, team=("red team", [5])))
    # No account, incomplete profile and already in a team all read the same.
    assert refused(4, "Blue", [999]) == refused(4, "Blue", [50]) == refused(4, "Blue", [2]) == ["This member can't be added."]
    fails("already_registered", lambda: join(store, 2, team_event, team=("Blue", [5])))
    assert len(store.find("Teams")) == 1 and row["status"] == "confirmed"
    assert len(store.find("Notifications")) == 3


def test_leader_cancels_the_whole_team(store, team_event):
    row = join(store, 1, team_event, team=("Red", [2, 3]))
    member = registration._by_student(store, team_event["id"], "2")
    fails("team_leader_only", lambda: registration.cancel(store, who(2), member["id"]))
    registration.cancel(store, who(1), row["id"])
    assert not seats(store, team_event) and len(seats(store, team_event, "cancelled")) == 3
    again = join(store, 1, team_event, team=("Red", [2, 3]))
    assert registration.views(store, [again], audit.now_ms())[0]["team"]["name"] == "Red"


class Crash(BaseException):
    pass


@pytest.mark.parametrize("after", range(1, 8))
def test_crash_at_any_write_is_recovered_by_retry(store, dept, team_event, monkeypatch, after):
    """The process dies after the nth write; nothing after it runs, not even clean-up."""
    ev = team_event
    count = 0
    real = {name: getattr(store, name) for name in ("insert", "update", "delete")}

    def dying(name):
        def call(*args):
            nonlocal count
            if count >= after:
                raise Crash
            count += 1
            return real[name](*args)
        return call
    for name in real:
        monkeypatch.setattr(store, name, dying(name))
    with pytest.raises(Crash):
        join(store, 1, ev, "crash-key-1", team=("Red", [2, 3]))
        raise Crash
    for name, method in real.items():
        monkeypatch.setattr(store, name, method)
    committed = len(seats(store, ev))
    later = audit.now_ms() + registration.HOLD_MS + 1
    monkeypatch.setattr(audit, "now_ms", lambda: later)
    row = join(store, 1, ev, "crash-key-1", team=("Red", [2, 3]))
    assert row["status"] == "confirmed" and (after < 4) == (committed == 0)
    assert len(seats(store, ev)) == 3 and len(store.find("Teams")) == 1
    clean(store, ev)


def test_abandoned_holds_do_not_keep_seats(store, dept, monkeypatch):
    ev = event(store, dept, capacity=1)
    students(store, dept, 1, 2, 3)
    team = store.insert("Teams", {"team_key": "k", "event_id": ev["id"], "team_name": "Gone", "leader_id": "1", "created_at": 1})
    store.insert("Registrations", {
        "registration_code": "EVT-AAAAAAAA", "event_id": ev["id"], "user_id": "2", "active_key": f"{ev['id']}:2", "seat_key": f"{ev['id']}:1",
        "idempotency_key": "x", "team_id": team["id"], "status": "pending", "created_at": 1})
    assert registration.list_mine(store, "2", None, 1, 20)["total"] == 0
    assert join(store, 3, ev)["status"] == "confirmed"


# --- cancelling and the API ---

def test_cancel_limits(store, dept):
    now = audit.now_ms()
    students(store, dept, 1, 2)
    row = join(store, 1, event(store, dept, cancel_until=now - 1))
    fails("cancellation_closed", lambda: registration.cancel(store, who(1), row["id"]))
    started = event(store, dept)
    row = join(store, 1, started)
    store.insert("Attendance", {"registration_code": row["registration_code"], "event_id": started["id"], "user_id": "1", "status": "absent"})
    fails("attendance_marked", lambda: registration.cancel(store, who(1), row["id"]))
    store.update("Events", started["id"], {"starts_at": now - 1})
    fails("cancellation_closed", lambda: registration.cancel(store, who(1), row["id"]))
    row = join(store, 2, event(store, dept))
    assert registration.cancel(store, who(2), row["id"]) == registration.cancel(store, who(2), row["id"])


def test_student_api(store, dept):
    api = Api(store)
    ev = event(store, dept, meeting_link="https://meet.example/x", venue="Hall; A, " + "é" * 60)
    body = {"fullName": " Asha R ", "registerNumber": "1112 ", "departmentId": dept, "studyYear": 2, "section": "a", "email": "x@evil.com"}
    assert api(1, "GET", "/me/profile").json()["complete"] is False
    saved = api(1, "PUT", "/me/profile", json=body).json()
    assert (saved["email"], saved["registerNumber"], saved["complete"], saved["mobile"]) == ("s1@rmkcet.ac.in", "1112", True, None)
    assert api(1, "PUT", "/me/profile", json={**body, "mobile": "+91 98765 43210"}).json()["mobile"]
    assert len(store.find("UserProfiles")) == 1
    assert api(1, "PUT", "/me/profile", json={**body, "registerNumber": "=1+1"}).status_code == 422
    assert api(1, "PUT", "/me/profile", json={**body, "departmentId": "999999"}).status_code == 422
    student_row(store, 2, dept)

    url = f"/events/{ev['id']}/registrations"
    assert api(1, "GET", f"/events/{ev['id']}/form").json() == {"versionId": None, "fields": []}
    assert api(1, "POST", url, json={}).status_code == 422
    made = api(1, "POST", url, json={"formVersionId": None, "answers": {}}, headers={"Idempotency-Key": key()})
    assert made.status_code == 201, made.text
    reg = made.json()
    assert reg["canCancel"] and reg["meetingLink"] and reg["event"]["id"] == ev["id"] and reg["team"] is None

    mine = f"/me/registrations/{reg['id']}"
    for method, path in (("POST", f"{mine}/cancel"), ("GET", f"{mine}/calendar.ics")):
        assert api(2, method, path).status_code == 404
    assert api(2, "GET", "/me/registrations").json()["total"] == 0
    assert api(1, "GET", "/me/registrations?tab=upcoming").json()["total"] == 1

    ics = api(1, "GET", f"{mine}/calendar.ics")
    assert ics.headers["content-type"].startswith("text/calendar")
    lines = ics.content.split(b"\r\n")
    assert all(len(line) <= 75 and b"\n" not in line for line in lines) and lines[-1] == b""
    unfolded = ics.content.replace(b"\r\n ", b"").decode()
    assert "SUMMARY:Robo\\, Day\r\n" in unfolded and "LOCATION:Hall\\; A\\, " + "é" * 60 in unfolded
    assert re.search(r"DTSTART:\d{8}T\d{6}Z\r\n", unfolded)

    note = api(1, "GET", "/me/notifications").json()["items"][0]
    assert api(2, "POST", f"/me/notifications/{note['id']}/read").status_code == 404
    assert api(1, "POST", f"/me/notifications/{note['id']}/read").json()["readAt"]

    gone = api(1, "POST", f"{mine}/cancel").json()
    assert (gone["status"], gone["canCancel"], gone["meetingLink"]) == ("cancelled", False, None)
    assert api(1, "GET", f"{mine}/calendar.ics").status_code == 409
    assert api(1, "GET", "/me/registrations?tab=cancelled").json()["total"] == 1
    assert api(1, "GET", "/me/registrations?tab=upcoming").json()["total"] == 0
    assert api(1, "GET", "/me/certificates").json() == {"items": [], "total": 0}


def test_notify_everyone_once(store, dept):
    ev = event(store, dept)
    students(store, dept, 1, 2, 3)
    rows = [join(store, u, ev) for u in (1, 2, 3)]
    registration.cancel(store, who(3), rows[2]["id"])
    assert notifications.notify_event_registrants(store, ev, "event_changed", "Moved", "New hall") == 2
    assert notifications.notify_event_registrants(store, ev, "event_changed", "Moved", "New hall") == 0
    assert notifications.notify_event_registrants(store, ev, "event_changed", "Moved", "Another hall") == 2


def test_profile_email_held_by_another_account(store, dept):
    student_row(store, 7, dept, email="s1@rmkcet.ac.in")
    body = {"fullName": "Asha", "registerNumber": "1112", "departmentId": dept, "studyYear": 2, "section": "A"}
    assert Api(store)(1, "PUT", "/me/profile", json=body).status_code == 409


@pytest.mark.parametrize("_", range(5))
def test_lowered_capacity_holds_in_a_race(_):
    store = RacyStore()
    dept = department(store)
    ev = event(store, dept, capacity=4)
    students(store, dept, *range(1, 30))
    for row in [join(store, u, ev) for u in range(1, 5)]:
        if not row["seat_key"].endswith(":4"):
            registration.cancel(store, who(row["user_id"]), row["id"])
    ev = store.update("Events", ev["id"], {"capacity": 3})
    assert codes(run_all([lambda u=u: join(store, u, ev) for u in range(5, 30)])) == {"ok": 2, "event_full": 23}
    clean(store, ev)


def test_failed_team_leaves_nothing_behind():
    store = Broken()
    dept = department(store)
    ev = event(store, dept, participation="team", team_min=2, team_max=3)
    version = with_form(store, ev, [{"key": "a", "type": "short_text", "label": "A", "required": True}])
    students(store, dept, 1, 2, 3)
    store.plan = ("FormResponses", "lost_reply")
    with pytest.raises(ConnectionError):
        join(store, 1, ev, team=("Red", [2, 3]), version=version, answers={"a": "x"})
    for table in ("Registrations", "Teams", "FormResponses", "Notifications"):
        assert not store.find(table)
    # Nobody has to wait: the name and the members are free straight away.
    assert join(store, 2, ev, team=("Red", [1, 3]), version=version, answers={"a": "x"})["status"] == "confirmed"
