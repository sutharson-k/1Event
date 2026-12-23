"""Shared setup for the Backend A tests: an app with MemoryStore, two departments and switchable users."""
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.auth.identity import Identity, current_identity
from app.errors import ApiError
from app.main import api_error, invalid as invalid_input
from app.permissions.policy import current_staff
from app.repositories.memory import MemoryStore
from app.repositories.storage import MemoryStorage, get_storage
from app.repositories.store import get_store
from app.routers import admin_events, admin_media, admin_org, public
from app.services.audit import now_ms
from app.services.org import get_inviter
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

HOUR = 3_600_000
SUPER, ADMIN1, ADMIN2, COORD, OTHER_COORD, STUDENT = "1", "2", "3", "4", "5", "6"


class FakeInviter:
    def __init__(self):
        self.sent = []

    def invite(self, email, first_name, last_name):
        self.sent.append(email)
        return str(900 + len(self.sent))


class World:
    def __init__(self):
        self.store, self.storage, self.inviter, self.user = MemoryStore(), MemoryStorage(), FakeInviter(), None
        self.d1 = self.store.insert("Departments", {"code": "CSE", "name": "Computing", "active": True, "display_order": 1})["id"]
        self.d2 = self.store.insert("Departments", {"code": "ECE", "name": "Electronics", "active": True, "display_order": 2})["id"]
        self.grants = {
            SUPER: self.grant(SUPER, "super_admin"), ADMIN1: self.grant(ADMIN1, "department_admin", self.d1),
            ADMIN2: self.grant(ADMIN2, "department_admin", self.d2), COORD: self.grant(COORD, "coordinator", self.d1),
            OTHER_COORD: self.grant(OTHER_COORD, "coordinator", self.d1),
        }
        app = FastAPI()
        app.add_exception_handler(ApiError, api_error)
        app.add_exception_handler(RequestValidationError, invalid_input)
        for module in (public, admin_events, admin_media, admin_org):
            app.include_router(module.router, prefix="/api/v1")

        def identity():
            if self.user is None:
                raise ApiError(401, "not_signed_in", "Sign in.")
            return Identity(self.user, f"u{self.user}@rmkcet.ac.in", "User", self.user, True)

        def lookup():
            def find():
                try:
                    return current_staff(identity(), self.store)
                except ApiError:
                    return None
            return find

        app.dependency_overrides = {
            get_store: lambda: self.store, get_storage: lambda: self.storage, get_inviter: lambda: self.inviter,
            current_identity: identity, public.get_staff_lookup: lookup,
        }
        self.client = TestClient(app, follow_redirects=False)

    def grant(self, user, role, department=None, active=True):
        return self.store.insert("RoleAssignments", {
            "assignment_key": f"{user}:{role}:{department or 0}", "user_id": user, "email": f"u{user}@rmkcet.ac.in",
            "role_name": role, "department_id": department, "active": active})["id"]

    def call(self, user, method, path, status=200, **kwargs):
        self.user = user
        response = self.client.request(method, "/api/v1" + path, **kwargs)
        assert response.status_code == status, (response.status_code, response.text)
        return response.json() if response.content else None

    def body(self, **changes):
        now = now_ms()
        return {"title": "Robotics Workshop", "departmentId": self.d1, "category": "workshop", "startsAt": now + 5 * HOUR,
                "endsAt": now + 8 * HOUR, "regOpensAt": now - HOUR, "regClosesAt": now + 4 * HOUR, "capacity": 10, **changes}

    def event(self, assigned=(), **changes):
        now = now_ms()
        event = self.store.insert("Events", {
            "title": "Sample", "department_id": self.d1, "category": "workshop", "publication_status": "published",
            "cancelled": False, "starts_at": now + 5 * HOUR, "ends_at": now + 8 * HOUR, "reg_opens_at": now - HOUR,
            "reg_closes_at": now + 4 * HOUR, "capacity": 10, "participation": "individual", "featured": False,
            "certificate_enabled": False, **changes})
        for user in assigned:
            self.store.insert("EventCoordinators", {"assignment_key": f"{event['id']}:{user}", "event_id": event["id"], "user_id": user})
        return event["id"]

    def past_event(self, **changes):
        now = now_ms()
        return self.event(**{"starts_at": now - 5 * HOUR, "ends_at": now - HOUR, "reg_opens_at": now - 9 * HOUR,
                             "reg_closes_at": now - 6 * HOUR, **changes})

    def photo(self, event, status="approved", kind="gallery", **changes):
        n = self.store.count("EventMedia")
        return self.store.insert("EventMedia", {
            "event_id": event, "kind": kind, "object_key": f"secret{n}", "thumb_key": f"t{n}", "display_key": f"d{n}",
            "is_cover": False, "approval_status": status, "alt_text": "A photo", "width": 10, "height": 10,
            "display_order": n, **changes})["id"]

    def register(self, event, seat, user=None, status="confirmed"):
        user = user or f"s{seat}"
        return self.store.insert("Registrations", {
            "registration_code": f"R{event}-{seat}", "event_id": event, "user_id": user, "active_key": f"{event}:{user}",
            "seat_key": f"{event}:{seat}", "idempotency_key": f"{user}:{event}:k", "status": status})["id"]

    def upload(self, user, event, kind="gallery", data=None, status=201):
        return self.call(user, "POST", f"/admin/events/{event}/media", status, data={"kind": kind},
                         files={"file": ("x.jpg", data or image(), "image/jpeg")})


def image(size=(800, 600), fmt="JPEG", mode="RGB", **save):
    out = io.BytesIO()
    Image.new(mode, size, "red" if mode == "RGB" else 0).save(out, fmt, **save)
    return out.getvalue()


@pytest.fixture
def w():
    return World()
