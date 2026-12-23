"""Totals for the departments someone manages. Counts only: no names or contact details."""
from collections import Counter
from datetime import datetime

from app.errors import ApiError
from app.permissions.policy import Actor, forbidden, require_department
from app.repositories.store import Row, Store
from app.services import audit, profiles
from app.services.attendance import IST
from app.services.registration import CANCELLED, CONFIRMED, fetch_in


def _share(part: int, whole: int) -> float | None:
    """A fraction from 0 to 1, or None when there is nothing to divide by."""
    return round(part / whole, 4) if whole else None


def _departments(store: Store, actor: Actor, department_id: str | None) -> list[Row]:
    if department_id is not None:
        require_department(actor, department_id)
        row = store.get("Departments", department_id)
        if row is None:
            raise ApiError(404, "department_not_found", "This department could not be found.")
        return [row]
    if actor.is_super:
        return store.find("Departments", order="name")
    if not actor.departments():
        raise forbidden()
    return fetch_in(store, "Departments", "id", actor.departments())


def summary(store: Store, actor: Actor, department_id: str | None) -> dict:
    departments, now = _departments(store, actor, department_id), audit.now_ms()
    events = fetch_in(store, "Events", "department_id", [d["id"] for d in departments],
                      [("publication_status", "in", ["published", "archived"])])
    rows = fetch_in(store, "Registrations", "event_id", [e["id"] for e in events], [("status", "in", [CONFIRMED, CANCELLED])])
    confirmed = [r for r in rows if r["status"] == CONFIRMED]
    codes = {r["registration_code"] for r in confirmed}
    marks = [a for a in fetch_in(store, "Attendance", "event_id", [e["id"] for e in events]) if a["registration_code"] in codes]
    people = profiles.by_users(store, [r["user_id"] for r in confirmed])

    registered = Counter(str(r["event_id"]) for r in confirmed)
    present = Counter(str(a["event_id"]) for a in marks if a["status"] == "present")

    def totals(group: list[Row]) -> dict:
        held = [e for e in group if not e["cancelled"]]
        over = [e for e in held if e["ends_at"] <= now]
        seats, people_in = sum(e["capacity"] for e in held), sum(registered[e["id"]] for e in held)
        return {
            "events": len(group), "cancelledEvents": len(group) - len(held), "registrations": people_in,
            "attended": sum(present[e["id"]] for e in held), "capacity": seats, "capacityUse": _share(people_in, seats),
            # Of the people registered for events that have finished, how many came.
            "conversion": _share(sum(present[e["id"]] for e in over), sum(registered[e["id"]] for e in over)),
        }

    def month(event: Row) -> str:
        return datetime.fromtimestamp(event["starts_at"] / 1000, IST).strftime("%Y-%m")

    years = Counter(people[r["user_id"]]["study_year"] for r in confirmed if r["user_id"] in people)
    popular = sorted((e for e in events if registered[e["id"]]), key=lambda e: (-registered[e["id"]], e["title"]))[:10]
    return {
        "totals": {**totals(events), "cancelledRegistrations": len(rows) - len(confirmed)},
        "attendance": {"present": sum(present.values()), "absent": len(marks) - sum(present.values()),
                       "unmarked": len(confirmed) - len(marks)},
        "byDepartment": [{"departmentId": d["id"], "code": d["code"], "name": d["name"],
                          **totals([e for e in events if str(e["department_id"]) == d["id"]])} for d in departments],
        "byMonth": [{"month": m, **totals([e for e in events if month(e) == m])} for m in sorted({month(e) for e in events})],
        "byYear": [{"studyYear": y, "registrations": n} for y, n in sorted(years.items(), key=lambda i: i[0] or 0)],
        "popularEvents": [{"id": e["id"], "title": e["title"], "registrations": registered[e["id"]], "capacity": e["capacity"],
                           "attended": present[e["id"]]} for e in popular],
    }
