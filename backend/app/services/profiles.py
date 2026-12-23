"""Student profiles. The email always comes from the verified identity."""
from app.auth.identity import Identity
from app.errors import ApiError
from app.repositories.store import DuplicateValue, Row, Store
from app.schemas.student import ProfileInput
from app.services import audit

_REQUIRED = ("full_name", "register_number", "department_id", "study_year", "section_name")


def is_complete(profile: Row | None) -> bool:
    return profile is not None and all(profile[name] not in (None, "") for name in _REQUIRED)


def by_user(store: Store, user_id: str) -> Row | None:
    return store.one("UserProfiles", [("user_id", "=", user_id)])


def by_users(store: Store, user_ids) -> dict[str, Row]:
    ids, found = sorted(set(user_ids)), {}
    for start in range(0, len(ids), 100):
        found.update({r["user_id"]: r for r in store.find("UserProfiles", [("user_id", "in", ids[start:start + 100])])})
    return found


def view(student: Identity, profile: Row | None) -> dict:
    row = profile or {}
    names = f"{student.first_name} {student.last_name}".strip()
    return {
        "email": student.email, "fullName": row.get("full_name") or names, "registerNumber": row.get("register_number"),
        "departmentId": str(row["department_id"]) if row.get("department_id") else None,
        "studyYear": row.get("study_year"), "section": row.get("section_name"), "mobile": row.get("mobile") or None,
        "complete": is_complete(profile),
    }


def save(store: Store, student: Identity, data: ProfileInput) -> Row:
    department = store.get("Departments", data.department_id)
    if department is None or not department["active"]:
        raise ApiError(422, "department_invalid", "Choose a department from the list.")
    values = {
        "email": student.email, "full_name": data.full_name, "register_number": data.register_number,
        "department_id": data.department_id, "study_year": data.study_year, "section_name": data.section,
        "mobile": data.mobile or None,
    }
    conflict = ApiError(409, "profile_conflict", "This email belongs to an older account. Contact the event office.")
    existing = by_user(store, student.user_id)
    try:
        if existing is None:
            return store.insert("UserProfiles", {**values, "user_id": student.user_id, "created_at": audit.now_ms()})
        return store.update("UserProfiles", existing["id"], values)
    except DuplicateValue:
        # Either two first saves at once (the row is ours: update it) or the email is held by another user ID.
        mine = by_user(store, student.user_id)
        if existing is not None or mine is None:
            raise conflict from None
    try:
        return store.update("UserProfiles", mine["id"], values)
    except DuplicateValue:
        raise conflict from None
