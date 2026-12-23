"""Events: public views, staff views and the publication lifecycle."""
import hashlib
import hmac
import json
from collections import Counter, defaultdict
from typing import get_args

from fastapi.exceptions import RequestValidationError

from app.errors import ApiError
from app.permissions import policy
from app.permissions.policy import COORDINATOR, Actor, can_on_event, forbidden
from app.repositories.store import DuplicateValue, Row, Store
from app.schemas.events import EventCreate, EventPatch
from app.services import audit, status
from app.services.notifications import try_notify

PREVIEW_WINDOW = 300_000
_REQUIRED = ("title", "department_id", "category", "starts_at", "ends_at", "reg_opens_at", "reg_closes_at",
             "capacity", "participation", "featured", "certificate_enabled")


# --- helpers -----------------------------------------------------------------

def invalid(field: str, message: str) -> RequestValidationError:
    """A 422 that names the field, in the same form as schema errors."""
    camel = field.split("_")[0] + "".join(p.title() for p in field.split("_")[1:])
    return RequestValidationError([{"type": "value_error", "loc": ("body", camel), "msg": message}])


def conflict(code: str, message: str) -> ApiError:
    return ApiError(409, code, message)


def find_in(store: Store, table: str, column: str, values, where=()) -> list[Row]:
    """Rows whose column is one of `values`, in batches instead of one query per value."""
    unique = sorted({str(v) for v in values if v is not None})
    rows = []
    for start in range(0, len(unique), 100):
        rows += store.find(table, [(column, "in", unique[start:start + 100]), *where])
    return rows


def page_of(items: list, page: int, size: int) -> tuple[list, int]:
    return items[(page - 1) * size:page * size], len(items)


def departments(store: Store, active_only: bool = False) -> dict[int, Row]:
    rows = store.find("Departments", [("active", "=", True)] if active_only else [])
    rows.sort(key=lambda d: (d["display_order"] is None, d["display_order"] or 0, d["name"].lower()))
    return {int(d["id"]): d for d in rows}


def department_json(row: Row | None, department_id: int | None = None) -> dict:
    if row is None:
        return {"id": str(department_id), "code": "", "name": "Unknown department", "description": None}
    return {"id": row["id"], "code": row["code"], "name": row["name"], "description": row["description"]}


# --- media links ---------------------------------------------------------------

def _preview_signature(media: Row, expires: int) -> str:
    # object_key is random and never leaves the server, so it can sign this item's links.
    return hmac.new(media["object_key"].encode(), f"{media['id']}:{expires}".encode(), hashlib.sha256).hexdigest()


def preview_allowed(media: Row, expires: int, signature: str) -> bool:
    return expires > audit.now_ms() and hmac.compare_digest(_preview_signature(media, expires).encode(), signature.encode())


def media_json(media: Row | None, staff: bool = False) -> dict | None:
    """Staff links carry a short-lived signature: an <img> tag cannot send a sign-in token."""
    if media is None:
        return None
    query = ""
    if staff:
        expires = (audit.now_ms() // PREVIEW_WINDOW + 2) * PREVIEW_WINDOW
        query = f"?expires={expires}&signature={_preview_signature(media, expires)}"
    base = f"/api/v1/media/{media['id']}"
    return {"id": media["id"], "thumbUrl": f"{base}/thumb{query}", "displayUrl": f"{base}/display{query}",
            "width": media["width"], "height": media["height"], "caption": media["caption"], "altText": media["alt_text"]}


# --- views -----------------------------------------------------------------------

def seats_taken(store: Store, event_ids) -> Counter:
    return Counter(r["event_id"] for r in find_in(store, "Registrations", "event_id", event_ids, [("status", "=", "confirmed")]))


def cards(store: Store, events: list[Row], staff: bool = False, taken: Counter | None = None, now: int | None = None) -> list[dict]:
    if not events:
        return []
    now = audit.now_ms() if now is None else now
    names = departments(store)
    taken = seats_taken(store, [e["id"] for e in events]) if taken is None else taken
    posters = {int(m["id"]): m for m in find_in(store, "EventMedia", "id", [e["poster_media_id"] for e in events])
               if staff or m["approval_status"] == "approved"}
    result = []
    for e in events:
        used = taken[int(e["id"])]
        result.append({
            "id": e["id"], "title": e["title"], "department": department_json(names.get(e["department_id"]), e["department_id"]),
            "category": e["category"], "eventType": e["event_type"], "startsAt": e["starts_at"], "endsAt": e["ends_at"],
            "venue": e["venue"], "regOpensAt": e["reg_opens_at"], "regClosesAt": e["reg_closes_at"],
            "timing": status.timing(e, now), "registrationStatus": status.registration(e, used, now),
            "seatsLeft": max(0, e["capacity"] - used), "capacity": e["capacity"],
            "poster": media_json(posters.get(e["poster_media_id"]), staff), "featured": bool(e["featured"]),
        })
    return result


def event_cards(store: Store, events: list[Row], now: int | None = None) -> dict[str, dict]:
    """Public cards keyed by event ID, for the student routes."""
    return {card["id"]: card for card in cards(store, events, now=now)}


def details(store: Store, events: list[Row], staff: bool = False, taken: Counter | None = None) -> list[dict]:
    galleries = {m["event_id"] for m in find_in(store, "EventMedia", "event_id", [e["id"] for e in events],
                                                [("kind", "=", "gallery"), ("approval_status", "=", "approved")])}
    result = []
    for e, card in zip(events, cards(store, events, staff, taken)):
        rules = json.loads(e["eligibility"] or "{}")
        result.append({
            **card, "description": e["description"] or "", "meetingLink": None,
            "eligibility": {"departmentIds": rules.get("departmentIds", []), "years": rules.get("years", [])},
            "participation": e["participation"], "teamMin": e["team_min"] or 1, "teamMax": e["team_max"] or 1,
            "contact": e["contact"], "instructions": e["instructions"], "cancelUntil": e["cancel_until"],
            "certificateEnabled": bool(e["certificate_enabled"]), "hasGallery": int(e["id"]) in galleries,
        })
    return result


class _Assignments:
    """Answers policy's coordinator lookup from rows already loaded."""

    def __init__(self, rows: list[Row]):
        self._rows = {r["assignment_key"]: r for r in rows}

    def one(self, table, where):
        return self._rows.get(where[0][2])


def staff_events(store: Store, actor: Actor, events: list[Row]) -> list[dict]:
    ids = [e["id"] for e in events]
    assigned = find_in(store, "EventCoordinators", "event_id", ids)
    known, people = _Assignments(assigned), defaultdict(list)
    for row in assigned:
        people[row["event_id"]].append(row["user_id"])
    taken = seats_taken(store, ids)
    return [{
        **detail, "publicationStatus": e["publication_status"], "reviewNote": e["review_note"],
        "meetingLink": e["meeting_link"], "registeredCount": taken[int(e["id"])], "coordinatorIds": people[int(e["id"])],
        "allowed": [a for a in get_args(policy.Action) if can_on_event(actor, known, e, a)],
    } for e, detail in zip(events, details(store, events, True, taken))]


# --- public ------------------------------------------------------------------------

def is_public(event: Row | None, active_departments) -> bool:
    return event is not None and event["publication_status"] == "published" and event["department_id"] in active_departments


def public_event(store: Store, event_id: str) -> Row:
    event = store.get("Events", event_id)
    if not is_public(event, departments(store, True)):
        raise ApiError(404, "event_not_found", "This event could not be found.")
    return event


def matches(event: Row, q: str | None) -> bool:
    text = " ".join(str(event[f] or "") for f in ("title", "description", "venue", "category")).lower().replace("_", " ")
    return all(word in text for word in (q or "").lower().replace("_", " ").split())


def by_timing(timing: str | None) -> list:
    """Filters for `timing`. 'upcoming' includes events in progress, so none is unreachable."""
    if timing is None:
        return []
    return [("cancelled", "=", False), ("ends_at", ">" if timing == "upcoming" else "<=", audit.now_ms())]


def public_list(store: Store, timing=None, department_id=None, category=None, q=None, sort=None) -> list[Row]:
    where = [("publication_status", "=", "published"), *by_timing(timing)]
    if department_id:
        where.append(("department_id", "=", department_id))
    if category:
        where.append(("category", "=", category))
    active = departments(store, True)
    order = sort_column(sort, timing)
    return [e for e in store.find("Events", where, order=order) if e["department_id"] in active and matches(e, q)]


def sort_column(sort: str | None, timing: str | None) -> str:
    sort = sort or ("startsAt" if timing == "upcoming" else "-startsAt")
    return "-starts_at" if sort.startswith("-") else "starts_at"


# --- staff -------------------------------------------------------------------------

def visible_events(store: Store, actor: Actor, where=()) -> list[Row]:
    """Events this person may view; agrees with policy.can_on_event."""
    if actor.is_super:
        return store.find("Events", list(where))
    rows = find_in(store, "Events", "department_id", actor.departments(), where)
    if any(g.role == COORDINATOR for g in actor.grants):
        seen = {e["id"] for e in rows}
        mine = store.find("EventCoordinators", [("user_id", "=", actor.user_id)])
        rows += [e for e in find_in(store, "Events", "id", [r["event_id"] for r in mine], where) if e["id"] not in seen]
    return rows


def _check(store: Store, event: Row) -> None:
    for field in _REQUIRED:
        if event.get(field) in (None, ""):
            raise invalid(field, "This field is required.")
    if event["ends_at"] <= event["starts_at"]:
        raise invalid("ends_at", "The event must end after it starts.")
    if event["reg_closes_at"] <= event["reg_opens_at"]:
        raise invalid("reg_closes_at", "Registration must close after it opens.")
    if event["reg_closes_at"] > event["ends_at"]:
        raise invalid("reg_closes_at", "Registration must close by the end of the event.")
    if event["participation"] == "team":
        low, high = event.get("team_min"), event.get("team_max")
        if low is None or high is None:
            raise invalid("team_min" if low is None else "team_max", "Enter the team size.")
        if high < max(low, 2):
            raise invalid("team_max", "The largest team must have at least 2 members and be no smaller than the smallest.")
        if high > event["capacity"]:
            raise invalid("team_max", "A team can't be larger than the event's capacity.")
    wanted = {int(i) for i in json.loads(event.get("eligibility") or "{}").get("departmentIds", [])}
    if wanted - set(departments(store)):
        raise invalid("eligibility", "One of the departments no longer exists.")


def _columns(body: EventPatch) -> Row:
    values = body.model_dump(exclude_unset=True)
    if values.get("eligibility") is not None:
        values["eligibility"] = json.dumps(body.eligibility.model_dump(by_alias=True))
    if values.get("department_id") is not None:
        values["department_id"] = int(values["department_id"])
    return values


def _require_target(store: Store, actor: Actor, department_id: int) -> None:
    if not actor.manages(department_id) and department_id not in actor.departments(COORDINATOR):
        raise forbidden()
    if department_id not in departments(store, True):
        raise invalid("department_id", "Choose an active department.")


def create(store: Store, actor: Actor, body: EventCreate) -> Row:
    values = {"participation": body.participation, "featured": body.featured,
              "certificate_enabled": body.certificate_enabled, **_columns(body)}
    department_id = values["department_id"]
    _require_target(store, actor, department_id)
    manager = actor.manages(department_id)
    if values["featured"] and not manager:
        raise forbidden()
    if values["participation"] == "individual":
        values.update(team_min=None, team_max=None)
    _check(store, values)
    now = audit.now_ms()
    event = store.insert("Events", {**values, "publication_status": "draft", "cancelled": False,
                                    "created_by": actor.user_id, "created_at": now, "updated_at": now})
    if not manager:
        _assign(store, event["id"], actor.user_id)
    audit.record(store, actor, "event.created", "event", event["id"], department_id)
    return event


def update(store: Store, actor: Actor, event: Row, body: EventPatch) -> Row:
    if event["publication_status"] == "archived" or event["cancelled"]:
        raise conflict("event_closed", "Cancelled and archived events can't be edited.")
    values = {k: v for k, v in _columns(body).items() if v != event[k]}
    manager = actor.manages(event["department_id"])
    target = values.get("department_id")
    if target is not None:
        _require_target(store, actor, target)
        if manager and not actor.manages(target):
            raise forbidden()
    if "featured" in values and not manager:
        raise forbidden()
    merged = {**event, **values}
    if merged["participation"] == "individual":
        merged.update(team_min=None, team_max=None)
        values.update({k: None for k in ("team_min", "team_max") if event[k] is not None})
    _check(store, merged)
    if not values:
        return event
    shrinking = merged["capacity"] < event["capacity"]
    if shrinking:
        _check_capacity(store, event["id"], merged["capacity"])
    updated = store.update("Events", event["id"], {**values, "updated_at": audit.now_ms()})
    if shrinking:
        try:
            _check_capacity(store, event["id"], merged["capacity"])
        except RequestValidationError:  # someone registered while the capacity was changing
            store.update("Events", event["id"], {"capacity": event["capacity"]})
            raise
    if target is not None:
        _drop_outsiders(store, event["id"], target)
    detail = {"fields": sorted(values)}
    if target is not None:
        detail["fromDepartmentId"] = str(event["department_id"])
    audit.record(store, actor, "event.updated", "event", event["id"], updated["department_id"], detail)
    return updated


def _check_capacity(store: Store, event_id: str, capacity: int) -> None:
    taken = store.count("Registrations", [("event_id", "=", event_id), ("status", "=", "confirmed")])
    if taken > capacity:
        raise invalid("capacity", f"{taken} people are registered. Capacity can't be lower than that.")


def _assign(store: Store, event_id: str, user_id: str) -> None:
    try:
        store.insert("EventCoordinators", {"assignment_key": f"{event_id}:{user_id}", "event_id": event_id,
                                           "user_id": user_id, "created_at": audit.now_ms()})
    except DuplicateValue:
        pass


def _coordinators_in(store: Store, department_id: int) -> set[str]:
    rows = store.find("RoleAssignments", [("department_id", "=", department_id), ("role_name", "=", COORDINATOR), ("active", "=", True)])
    return {r["user_id"] for r in rows}


def _drop_outsiders(store: Store, event_id: str, department_id: int) -> None:
    allowed = _coordinators_in(store, department_id)
    for row in store.find("EventCoordinators", [("event_id", "=", event_id)]):
        if row["user_id"] not in allowed:
            store.delete("EventCoordinators", row["id"])


def set_coordinators(store: Store, actor: Actor, event: Row, user_ids: list[str]) -> None:
    wanted = set(user_ids)
    if wanted - _coordinators_in(store, event["department_id"]):
        raise invalid("user_ids", "Choose active coordinators from this event's department.")
    current = {r["user_id"]: r for r in store.find("EventCoordinators", [("event_id", "=", event["id"])])}
    for user_id in sorted(wanted - set(current)):
        _assign(store, event["id"], user_id)
    for user_id in set(current) - wanted:
        store.delete("EventCoordinators", current[user_id]["id"])
    audit.record(store, actor, "event.coordinators_changed", "event", event["id"], event["department_id"],
                 {"userIds": sorted(wanted)})


def _move(store: Store, actor: Actor, event: Row, action: str, values: Row) -> Row:
    updated = store.update("Events", event["id"], {**values, "updated_at": audit.now_ms()})
    audit.record(store, actor, f"event.{action}", "event", event["id"], event["department_id"],
                 {"from": event["publication_status"]})
    return updated


def _require_status(event: Row, *allowed: str) -> None:
    if event["publication_status"] not in allowed:
        raise conflict("wrong_status", f"This can't be done while the event is {event['publication_status'].replace('_', ' ')}.")


def submit(store: Store, actor: Actor, event: Row) -> Row:
    _require_status(event, "draft", "rejected")
    _check(store, event)
    return _move(store, actor, event, "submitted", {"publication_status": "pending_approval", "review_note": None})


def publish(store: Store, actor: Actor, event: Row) -> Row:
    _require_status(event, "draft", "rejected", "pending_approval")
    _check(store, event)
    if event["department_id"] not in departments(store, True):
        raise conflict("department_inactive", "This event's department is inactive.")
    poster = store.get("EventMedia", event["poster_media_id"]) if event["poster_media_id"] else None
    if poster and poster["approval_status"] == "pending":
        store.update("EventMedia", poster["id"], {"approval_status": "approved"})
        audit.record(store, actor, "media.approved", "media", poster["id"], event["department_id"], {"with": "event"})
    return _move(store, actor, event, "published", {"publication_status": "published", "review_note": None})


def reject(store: Store, actor: Actor, event: Row, note: str) -> Row:
    _require_status(event, "pending_approval")
    return _move(store, actor, event, "rejected", {"publication_status": "rejected", "review_note": note})


def cancel(store: Store, actor: Actor, event: Row) -> Row:
    _require_status(event, "published")
    if status.timing(event, audit.now_ms()) in ("cancelled", "completed"):
        raise conflict("event_over", "This event is already cancelled or over.")
    updated = _move(store, actor, event, "cancelled", {"cancelled": True})
    people = store.find("Registrations", [("event_id", "=", event["id"]), ("status", "=", "confirmed")])
    for user_id in dict.fromkeys(r["user_id"] for r in people):
        # Same key as functions/notifications, so nobody is told twice.
        try_notify(store, user_id, "event_cancelled", f"Cancelled: {event['title']}", "This event has been cancelled.",
                   event["id"], f"event_cancelled:{event['id']}:{user_id}")
    return updated


def archive(store: Store, actor: Actor, event: Row) -> Row:
    _require_status(event, "draft", "rejected", "pending_approval", "published")
    if event["publication_status"] == "published" and status.timing(event, audit.now_ms()) in ("upcoming", "ongoing"):
        raise conflict("event_active", "Cancel this event before archiving it.")
    return _move(store, actor, event, "archived", {"publication_status": "archived"})
