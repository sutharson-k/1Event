"""Shared set-up for the registration, forms, attendance and reports tests."""
import itertools
import json
import random
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main
from app.auth.identity import Identity, current_identity
from app.repositories.memory import MemoryStore
from app.repositories.store import DuplicateValue, get_store
from app.routers import admin_registrations, admin_reports, student
from app.services import audit, registration

HOUR = 3_600_000
_keys = itertools.count()


class RacyStore(MemoryStore):
    """Like the real store: calls take a moment, and a clash does not say which column it was."""

    def find(self, *args, **kwargs):
        time.sleep(random.uniform(0, 0.002))
        return super().find(*args, **kwargs)

    def insert(self, table, values):
        time.sleep(random.uniform(0, 0.002))
        try:
            return super().insert(table, values)
        except DuplicateValue:
            raise DuplicateValue(None) from None


def fake_cards(store, events, now):
    return {e["id"]: {"id": e["id"], "title": e["title"]} for e in events}


def key():
    return f"client-key-{next(_keys)}"


def who(uid):
    return Identity(str(uid), f"s{uid}@rmkcet.ac.in", "Stu", str(uid), True)


def department(store, code="CSE"):
    return store.insert("Departments", {"code": code, "name": code, "active": True})["id"]


def event(store, dept, **changes):
    now = audit.now_ms()
    return store.insert("Events", {
        "title": "Robo, Day", "department_id": dept, "category": "workshop", "publication_status": "published", "cancelled": False,
        "starts_at": now + 48 * HOUR, "ends_at": now + 50 * HOUR, "reg_opens_at": now - HOUR, "reg_closes_at": now + 24 * HOUR,
        "capacity": 10, "participation": "individual", "featured": False, "certificate_enabled": False, **changes})


def student_row(store, uid, dept, **changes):
    return store.insert("UserProfiles", {
        "user_id": str(uid), "email": f"s{uid}@rmkcet.ac.in", "full_name": f"Student {uid}", "register_number": f"1111{uid}",
        "department_id": dept, "study_year": 2, "section_name": "A", **changes})


def grant(store, uid, role, dept=None):
    store.insert("RoleAssignments", {"assignment_key": f"{uid}:{role}:{dept or 0}", "user_id": str(uid), "email": f"s{uid}@rmkcet.ac.in",
                                     "role_name": role, "department_id": dept, "active": True})


def join(store, uid, ev, client_key=None, team=None, version=None, answers=None):
    from app.schemas.student import TeamInput
    team = TeamInput(name=team[0], member_emails=[f"s{m}@rmkcet.ac.in" for m in team[1]]) if team else None
    return registration.register(store, who(uid), ev["id"], client_key or key(), version, answers or {}, team)


def seats(store, ev, status="confirmed"):
    return store.find("Registrations", [("event_id", "=", ev["id"]), ("status", "=", status)])


def with_form(store, ev, fields):
    version = store.insert("FormVersions", {"version_key": f"{ev['id']}:1", "event_id": ev["id"], "version_number": 1, "fields_json": json.dumps(fields)})
    store.update("Events", ev["id"], {"form_version_id": version["id"]})
    return version["id"]


class Api:
    """The real routers and error handlers, signed in as whoever `as_user` says."""

    def __init__(self, store):
        app = FastAPI(exception_handlers=main.app.exception_handlers)
        for module in (student, admin_registrations, admin_reports):
            app.include_router(module.router, prefix="/api/v1")
        self.user = who(1)
        app.dependency_overrides[get_store] = lambda: store
        app.dependency_overrides[current_identity] = lambda: self.user
        self.client = TestClient(app)

    def __call__(self, uid, method, path, **kwargs):
        self.user = who(uid)
        return self.client.request(method, f"/api/v1{path}", **kwargs)
