"""Staff, departments, settings and the audit log."""
import json
from typing import Protocol

from fastapi import Depends
from zcatalyst_sdk.exceptions import CatalystAPIError

from app.catalyst.gateway import CatalystGateway, get_gateway
from app.errors import ApiError
from app.permissions.policy import COORDINATOR, SUPER, Actor, forbidden
from app.repositories.store import DuplicateValue, Row, Store
from app.schemas.org import DepartmentCreate, DepartmentPatch, SettingsIn, StaffCreate
from app.services import audit
from app.services.events import conflict, department_json, departments, find_in, invalid


class Inviter(Protocol):
    def invite(self, email: str, first_name: str, last_name: str) -> str:
        """Email an invitation and return the Catalyst user ID."""


class CatalystInviter:
    def __init__(self, gateway: CatalystGateway):
        self._gateway = gateway

    def invite(self, email, first_name, last_name):
        try:
            with self._gateway.app("admin") as app:
                auth = app.authentication()
                try:
                    user = auth.register_user(
                        {"platform_type": "web"},
                        {"first_name": first_name, "last_name": last_name, "email_id": email})["user_details"]
                except CatalystAPIError:
                    # Most likely they already have an account. If not, report the original failure.
                    known = (u for u in auth.get_all_users() or [] if (u.get("email_id") or "").lower() == email)
                    user = next(known, None)
                    if user is None:
                        raise
                return str(user["user_id"])
        except CatalystAPIError as err:
            raise ApiError(502, "invitation_failed", "The invitation could not be sent. Try again shortly.") from err


def get_inviter(gateway: CatalystGateway = Depends(get_gateway)) -> Inviter:
    return CatalystInviter(gateway)


# --- staff ------------------------------------------------------------------

def _may_grant(actor: Actor, role: str, department_id: int | None) -> bool:
    return actor.is_super or (role == COORDINATOR and department_id in actor.departments())


def _require_admin(actor: Actor) -> None:
    if not actor.is_super and not actor.departments():
        raise forbidden()


def staff_json(store: Store, rows: list[Row]) -> list[dict]:
    names = {p["user_id"]: p["full_name"] for p in find_in(store, "UserProfiles", "user_id", [r["user_id"] for r in rows])}
    return [{"id": r["id"], "userId": r["user_id"], "email": r["email"], "name": names.get(r["user_id"]), "role": r["role_name"],
             "departmentId": str(r["department_id"]) if r["department_id"] else None, "active": bool(r["active"]),
             "createdAt": r["created_at"]} for r in rows]


def staff(store: Store, actor: Actor) -> list[Row]:
    _require_admin(actor)
    rows = store.find("RoleAssignments") if actor.is_super else find_in(store, "RoleAssignments", "department_id", actor.departments())
    return sorted(rows, key=lambda r: (r["email"], int(r["id"])))


def add_staff(store: Store, inviter: Inviter, actor: Actor, body: StaffCreate) -> Row:
    _require_admin(actor)
    department_id = int(body.department_id) if body.department_id else None
    if not _may_grant(actor, body.role, department_id):
        raise forbidden()
    if body.role == SUPER:
        if department_id is not None:
            raise invalid("department_id", "A super admin isn't tied to a department.")
    elif department_id not in departments(store, True):
        raise invalid("department_id", "Choose an active department.")
    if body.email == actor.identity.email:
        raise conflict("own_access", "You can't change your own access.")
    where = [("email", "=", body.email)]
    known = store.one("UserProfiles", where) or store.one("RoleAssignments", where)
    user_id = known["user_id"] if known else inviter.invite(body.email, body.first_name, body.last_name)
    if user_id == actor.user_id:
        raise conflict("own_access", "You can't change your own access.")
    key = f"{user_id}:{body.role}:{department_id or 0}"
    row = store.one("RoleAssignments", [("assignment_key", "=", key)])
    if row and not row["active"]:
        row = store.update("RoleAssignments", row["id"], {"active": True, "granted_by": actor.user_id})
    elif row:
        raise conflict("already_staff", "This person already has that role.")
    else:
        try:
            row = store.insert("RoleAssignments", {
                "assignment_key": key, "user_id": user_id, "email": body.email, "role_name": body.role,
                "department_id": department_id, "active": True, "granted_by": actor.user_id, "created_at": audit.now_ms()})
        except DuplicateValue:
            raise conflict("already_staff", "This person already has that role.") from None
    audit.record(store, actor, "staff.granted", "staff", row["id"], department_id, {"role": body.role, "userId": user_id})
    return row


def set_staff_active(store: Store, actor: Actor, assignment_id: str, active: bool) -> Row:
    _require_admin(actor)
    row = store.get("RoleAssignments", assignment_id)
    if row is None or not (actor.is_super or row["department_id"] in actor.departments()):
        raise ApiError(404, "staff_not_found", "This staff member could not be found.")
    if not _may_grant(actor, row["role_name"], row["department_id"]):
        raise forbidden()
    if row["user_id"] == actor.user_id:
        raise conflict("own_access", "You can't change your own access.")
    if bool(row["active"]) == active:
        return row
    last_admin = conflict("last_super_admin", "The last active super admin can't be deactivated.")
    supers = [("role_name", "=", SUPER), ("active", "=", True)]
    if row["role_name"] == SUPER and not active and store.count("RoleAssignments", supers) <= 1:
        raise last_admin
    updated = store.update("RoleAssignments", row["id"], {"active": active})
    if row["role_name"] == SUPER and not active and store.count("RoleAssignments", supers) == 0:
        store.update("RoleAssignments", row["id"], {"active": True})  # two admins removed each other at once
        raise last_admin
    if row["role_name"] == COORDINATOR and not active:
        _unassign(store, row["user_id"], row["department_id"])
    audit.record(store, actor, "staff.activated" if active else "staff.deactivated", "staff", row["id"],
                 row["department_id"], {"role": row["role_name"], "userId": row["user_id"]})
    return updated


def _unassign(store: Store, user_id: str, department_id: int) -> None:
    """Policy accepts any coordinator grant plus an assignment, so someone who still
    coordinates another department would otherwise keep this one's events."""
    mine = store.find("EventCoordinators", [("user_id", "=", user_id)])
    here = {int(e["id"]) for e in find_in(store, "Events", "id", [r["event_id"] for r in mine], [("department_id", "=", department_id)])}
    for row in mine:
        if row["event_id"] in here:
            store.delete("EventCoordinators", row["id"])


# --- departments, settings, audit ---------------------------------------------

def admin_department_json(row: Row) -> dict:
    return {**department_json(row), "displayOrder": row["display_order"], "active": bool(row["active"])}


def save_department(store: Store, actor: Actor, body: DepartmentCreate | DepartmentPatch, department_id: str | None = None) -> Row:
    values = body.model_dump(exclude_unset=True)
    for field in ("code", "name", "active"):
        if values.get(field, "") is None:
            raise invalid(field, "This field is required.")
    if department_id and store.get("Departments", department_id) is None:
        raise ApiError(404, "department_not_found", "This department could not be found.")
    try:
        row = store.update("Departments", department_id, values) if department_id else store.insert("Departments", {**values, "active": True})
    except DuplicateValue:
        raise conflict("duplicate_code", "Another department already uses this code.") from None
    audit.record(store, actor, "department.updated" if department_id else "department.created", "department", row["id"],
                 int(row["id"]), {"fields": sorted(values)})
    return row


def public_settings(store: Store) -> dict:
    return {r["setting_key"]: r["setting_value"] for r in store.find("CollegeSettings", [("is_public", "=", True)])}


def all_settings(store: Store) -> list[dict]:
    return [{"key": r["setting_key"], "value": r["setting_value"], "isPublic": bool(r["is_public"])}
            for r in store.find("CollegeSettings", order="setting_key")]


def save_settings(store: Store, actor: Actor, body: SettingsIn) -> None:
    current = {r["setting_key"]: r for r in store.find("CollegeSettings")}
    items = {i.key: i for i in body.items}
    for key, item in items.items():
        values = {"setting_key": key, "setting_value": item.value, "is_public": item.is_public,
                  "updated_by": actor.user_id, "updated_at": audit.now_ms()}
        if key in current:
            store.update("CollegeSettings", current[key]["id"], values)
        else:
            store.insert("CollegeSettings", values)
    audit.record(store, actor, "settings.updated", "settings", "college", None, {"keys": sorted(items)})


def audit_page(store: Store, page: int, size: int) -> tuple[list[dict], int]:
    rows = store.find("AuditLogs", order="-created_at", limit=size, offset=(page - 1) * size)
    return [{"id": r["id"], "actorId": r["actor_id"], "actorRole": r["actor_role"], "action": r["action"],
             "entityType": r["entity_type"], "entityId": r["entity_id"],
             "departmentId": str(r["department_id"]) if r["department_id"] else None,
             "detail": _detail(r["detail"]), "createdAt": r["created_at"]} for r in rows], store.count("AuditLogs")


def _detail(text: str | None) -> dict:
    try:
        return json.loads(text or "{}")
    except ValueError:  # cut off at the column limit
        return {}
