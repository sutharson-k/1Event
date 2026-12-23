"""Who may do what. Every protected route uses these; the browser's opinion is never used."""
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends

from app.auth.identity import Identity, current_identity
from app.errors import ApiError
from app.repositories.store import Row, Store, get_store

SUPER, DEPARTMENT, COORDINATOR = "super_admin", "department_admin", "coordinator"
Action = Literal["view", "edit", "submit", "publish", "registrations", "attendance", "upload", "approve_media", "assign"]
_COORDINATOR_ACTIONS = {"view", "edit", "submit", "registrations", "attendance", "upload"}
_EDITABLE_BY_COORDINATOR = {"draft", "rejected"}


@dataclass(frozen=True)
class Grant:
    role: str
    department_id: int | None


@dataclass(frozen=True)
class Actor:
    identity: Identity
    grants: tuple[Grant, ...]

    @property
    def user_id(self) -> str:
        return self.identity.user_id

    @property
    def is_super(self) -> bool:
        return any(g.role == SUPER for g in self.grants)

    @property
    def role(self) -> str:
        return next(r for r in (SUPER, DEPARTMENT, COORDINATOR) if any(g.role == r for g in self.grants))

    def departments(self, role: str = DEPARTMENT) -> set[int]:
        return {g.department_id for g in self.grants if g.role == role and g.department_id is not None}

    def manages(self, department_id: int | None) -> bool:
        return self.is_super or (department_id is not None and int(department_id) in self.departments())


def forbidden() -> ApiError:
    return ApiError(403, "forbidden", "You don't have access to this.")


def current_staff(identity: Identity = Depends(current_identity), store: Store = Depends(get_store)) -> Actor:
    if not identity.confirmed:
        raise ApiError(403, "email_unverified", "Verify your email to continue.")
    rows = store.find("RoleAssignments", [("user_id", "=", identity.user_id), ("active", "=", True)])
    grants = tuple(
        Grant(r["role_name"], r["department_id"]) for r in rows if r["role_name"] in (SUPER, DEPARTMENT, COORDINATOR)
    )
    if not grants:
        raise forbidden()
    return Actor(identity, grants)


def require_super(actor: Actor = Depends(current_staff)) -> Actor:
    if not actor.is_super:
        raise forbidden()
    return actor


def require_department(actor: Actor, department_id: int | None) -> None:
    if not actor.manages(department_id):
        raise forbidden()


def can_on_event(actor: Actor, store: Store, event: Row, action: Action) -> bool:
    if actor.manages(event["department_id"]):
        return True
    if action not in _COORDINATOR_ACTIONS or int(event["department_id"]) not in actor.departments(COORDINATOR):
        return False
    if store.one("EventCoordinators", [("assignment_key", "=", f"{event['id']}:{actor.user_id}")]) is None:
        return False
    return action not in ("edit", "submit") or event["publication_status"] in _EDITABLE_BY_COORDINATOR


def load_event(actor: Actor, store: Store, event_id: str | int, action: Action) -> Row:
    """Fetch an event for a staff action. Missing and off-limits events look the same."""
    event = store.get("Events", event_id)
    if event is None or not can_on_event(actor, store, event, "view"):
        raise ApiError(404, "event_not_found", "This event could not be found.")
    if not can_on_event(actor, store, event, action):
        raise forbidden()
    return event
