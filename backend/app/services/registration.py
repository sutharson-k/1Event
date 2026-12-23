"""Registering for events, cancelling, and the student's view of a registration.

There are no transactions. The one safe primitive is that inserting a taken unique value fails, so
one inserted row is the commit point and everything else is arranged around it:

1. Check everything: profile, event, eligibility, answers, team. Nothing is written yet.
2. Teams only: insert the Teams row (it reserves the name and acts as the leader's lock), then one
   "pending" registration per member. Each holds a seat and that student's one place in the event.
   Nothing shows a pending row to anyone.
3. Save the answers under the leader's registration code. Answers are only ever read through a
   registration, so if step 4 fails they are invisible (and are deleted).
4. Insert the leader's (or lone student's) "confirmed" row. This is the commit: it cannot exist
   without its answers or its team.
5. Turn the members' rows to "confirmed".

A failure before 4 undoes the earlier steps. A crash is settled by whoever meets the leftovers next
(`settle_team`): after 4 the members are confirmed; before it the holds are removed once they are
older than HOLD_MS. Requests give up at WORK_MS, well before that, so live work is never removed.
"""
import hashlib
import json
import logging
import random
import re
import secrets
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.auth.college_email import normalize_college_email
from app.auth.identity import Identity
from app.errors import ApiError
from app.repositories.store import DuplicateValue, Row, Store
from app.schemas.student import TeamInput
from app.services import audit, forms, notifications, profiles, status
from app.services.events import event_cards

log = logging.getLogger("eventhub")

PENDING, CONFIRMED, CANCELLED = "pending", "confirmed", "cancelled"
WORK_MS, HOLD_MS = 15_000, 40_000
_ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"  # no 0/O, 1/I/L or U


class _Blocked(Exception):
    """A seat or student is held by a team registration that is still being saved."""


class _Unsure(ApiError):
    """The commit may or may not have been saved. Undo nothing; a retry with the same key finds out."""


class _Repeat(Exception):
    """The same request (same key) was already saved, as `row`."""

    def __init__(self, row: Row):
        self.row = row


def _busy(kind=ApiError) -> ApiError:
    return kind(503, "busy", "Registration is busy right now. Please try again in a moment.")


def _already() -> ApiError:
    return ApiError(409, "already_registered", "You are already registered for this event.")


@dataclass
class _Job:
    store: Store
    event: Row
    leader_id: str
    key: str
    code: str
    size: int
    deadline: int
    team: Row | None = None
    answers_saved: bool = False
    held: set[str] = field(default_factory=set)
    free: list[int] = field(default_factory=list)


def _by_key(store: Store, key: str) -> Row | None:
    return store.one("Registrations", [("idempotency_key", "=", key)])


def _by_student(store: Store, event_id, user_id: str) -> Row | None:
    return store.one("Registrations", [("active_key", "=", f"{event_id}:{user_id}")])


def _new_code(store: Store) -> str:
    while True:  # the column is not unique, so look before using it
        code = "EVT-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if store.one("Registrations", [("registration_code", "=", code)]) is None:
            return code


# --- Step 1: checks ---------------------------------------------------------------------------

def published_event(store: Store, event_id: str) -> Row:
    event = store.get("Events", event_id)
    if event is None or event["publication_status"] != "published":
        raise ApiError(404, "event_not_found", "This event could not be found.")
    return event


def _eligible(event: Row, profile: Row) -> bool:
    rules = json.loads(event["eligibility"] or "{}") or {}
    departments, years = rules.get("departmentIds") or [], rules.get("years") or []
    return (not departments or str(profile["department_id"]) in map(str, departments)) and (
        not years or str(profile["study_year"]) in map(str, years))


def _check_open(event: Row, now: int) -> None:
    state = status.registration(event, 0, now)
    if state == "not_yet_open":
        raise ApiError(409, "registration_not_open", "Registration has not opened yet.")
    if state != "open":
        raise ApiError(409, "registration_closed", "Registration for this event is closed.")


def _check_team(store: Store, event: Row, student: Identity, team: TeamInput | None) -> list[str]:
    """Return the other members' user IDs."""
    if event["participation"] != "team":
        if team is not None:
            raise ApiError(422, "team_not_allowed", "This event is for individual participants.")
        return []
    if team is None:
        raise forms.field_errors({"team": "Enter your team's name and members."})
    emails = [normalize_college_email(e) for e in team.member_emails]
    if student.email in emails:
        raise forms.field_errors({"team.memberEmails": "You are already in the team. List only the other members."})
    known = [e for e in emails if e]
    if len(set(known)) != len(known):
        raise forms.field_errors({"team.memberEmails": "Each member can be listed only once."})
    low, high, size = event["team_min"] or 1, event["team_max"] or event["capacity"], 1 + len(emails)
    if not low <= size <= high:
        raise forms.field_errors({"team.memberEmails": f"A team needs {low} to {high} people, including you."})
    found = {r["email"]: r for r in store.find("UserProfiles", [("email", "in", known)])}
    errors, members = {}, []
    for index, email in enumerate(emails):
        profile = found.get(email) if email else None
        # One message for every reason, so it never reveals whether someone has an account.
        if not profiles.is_complete(profile) or not _eligible(event, profile) or (
                (held := _by_student(store, event["id"], profile["user_id"])) and held["status"] == CONFIRMED):
            errors[f"team.memberEmails.{index}"] = "This member can't be added."
        else:
            members.append(profile["user_id"])
    if errors:
        raise forms.field_errors(errors)
    return members


# --- Steps 2 to 5: saving -----------------------------------------------------------------------

def register(store: Store, student: Identity, event_id: str, client_key: str, form_version_id: str | None,
             answers: dict, team: TeamInput | None) -> Row:
    key = f"{student.user_id}:{event_id}:{client_key}"
    if original := _by_key(store, key):
        if original["team_id"] and original["status"] == CONFIRMED:
            _promote(store, original["team_id"])
        return original
    now = audit.now_ms()
    event = published_event(store, event_id)
    _check_open(event, now)
    profile = profiles.by_user(store, student.user_id)
    if not profiles.is_complete(profile):
        raise ApiError(409, "profile_incomplete", "Complete your profile before registering.")
    if not _eligible(event, profile):
        raise ApiError(403, "not_eligible", "This event is not open to your department or year.")
    mine = _by_student(store, event_id, student.user_id)
    if mine and mine["idempotency_key"] == key:
        return mine
    if mine and mine["status"] == CONFIRMED:
        raise _already()
    members = _check_team(store, event, student, team)
    text = forms.check_answers(store, event, form_version_id, answers)

    job = _Job(store, event, student.user_id, key, _new_code(store), 1 + len(members), now + WORK_MS)
    try:
        row = _save(job, members, team.name if team else None, text, form_version_id)
    except _Repeat as repeat:
        _undo(job)
        return repeat.row
    except _Unsure:
        raise
    except BaseException:
        _undo(job)
        raise
    # Everything is saved. Nothing below may fail the request.
    try:
        if job.team:
            _promote(store, job.team["id"])
        for person in _team_rows(store, job.team["id"], CONFIRMED) if job.team else [row]:
            _announce(store, person, event, "registration_confirmed", "You're registered",
                      f"Your registration for {event['title']} is confirmed. Code: {person['registration_code']}")
    except Exception as err:  # settled when next read
        log.warning("registration follow-up incomplete event=%s error=%s", event_id, type(err).__name__)
    return row


def _save(job: _Job, members: list[str], team_name: str | None, answers: str | None, version_id: str | None) -> Row:
    if team_name is not None:
        _open_team(job, team_name)
    while True:
        try:
            for user_id in members:
                if user_id not in job.held:
                    key = f"{user_id}:{job.event['id']}:t:{job.team['id']}"
                    _take_seat(job, user_id, key, PENDING, _new_code(job.store))
                    job.held.add(user_id)
            if answers is not None and not job.answers_saved:
                job.answers_saved = True  # set first: a failed insert may still have been saved
                job.store.insert("FormResponses", {
                    "registration_code": job.code, "form_version_id": version_id, "answers": answers, "created_at": audit.now_ms()})
            return _take_seat(job, job.leader_id, job.key, CONFIRMED, job.code)
        except _Blocked:
            _give_way(job)


def _take_seat(job: _Job, user_id: str, key: str, state: str, code: str) -> Row:
    """Insert one registration on any free seat."""
    store, event_id = job.store, job.event["id"]
    while True:
        if audit.now_ms() > job.deadline:
            raise _busy()
        if not job.free:
            job.free = _free_seats(job)
        seat = job.free.pop()
        try:
            return store.insert("Registrations", {
                "registration_code": code, "event_id": event_id, "user_id": user_id, "active_key": f"{event_id}:{user_id}",
                "seat_key": f"{event_id}:{seat}", "idempotency_key": key, "team_id": job.team["id"] if job.team else None,
                "status": state, "created_at": audit.now_ms()})
        except DuplicateValue:
            # The store may not say which column clashed, so look. Neither found means the seat went.
            holder = _by_key(store, key) or _by_student(store, event_id, user_id)
            if holder is None:
                continue
            if holder["idempotency_key"] == key:
                raise _Repeat(holder) from None
            if holder["status"] == PENDING:
                raise _Blocked from None
            if user_id == job.leader_id:
                raise _already() from None
            raise ApiError(409, "member_unavailable", "One of the members can't be added to this team.") from None
        except Exception as err:
            if state != CONFIRMED:
                raise
            try:
                saved = _by_key(store, key)
            except Exception:
                saved = None
            if saved:
                return saved
            raise _busy(_Unsure) from err


def _free_seats(job: _Job) -> list[int]:
    """Free seat numbers in random order. "Full" is decided by confirmed seats only, never by holds."""
    rows = job.store.find("Registrations", [("event_id", "=", job.event["id"]), ("status", "in", [CONFIRMED, PENDING])])
    capacity = job.event["capacity"]
    if sum(r["status"] == CONFIRMED for r in rows) + job.size > capacity:
        # The seats may be gone because a parallel copy of this very request took one.
        for row in rows:
            if row["user_id"] == job.leader_id and row["status"] == CONFIRMED:
                raise _Repeat(row) if row["idempotency_key"] == job.key else _already()
        text = "This event is full." if job.size == 1 else "There are not enough seats left for your team."
        raise ApiError(409, "event_full", text)
    taken = {int(r["seat_key"].rpartition(":")[2]) for r in rows if not r["seat_key"].startswith("cancelled:")}
    free = [n for n in range(1, capacity + 1) if n not in taken]
    # If capacity was lowered, people may sit on higher numbers. Keep as many top seats empty for them.
    free = free[:max(0, len(free) - sum(n > capacity for n in taken))]
    if not free:
        raise _Blocked
    random.shuffle(free)
    return free


def _give_way(job: _Job) -> None:
    """Wait for other teams' holds to settle. The oldest team keeps its holds, so someone always finishes."""
    if audit.now_ms() > job.deadline:
        raise _busy()
    others = settle_event(job.store, job.event["id"], skip=job.team)
    if job.team and any(team_id < int(job.team["id"]) for team_id in others):
        for row in _team_rows(job.store, job.team["id"], PENDING):
            job.store.delete("Registrations", row["id"])
        job.held.clear()
    job.free = []
    time.sleep(random.uniform(0.02, 0.1))


def _team_key(event_id, name: str) -> str:
    plain = " ".join(unicodedata.normalize("NFKC", name).casefold().split())
    return f"{event_id}:{hashlib.sha256(plain.encode()).hexdigest()[:40]}"


def _open_team(job: _Job, name: str) -> None:
    """Reserve the team name."""
    store, key = job.store, _team_key(job.event["id"], name)
    while True:
        try:
            job.team = store.insert("Teams", {
                "team_key": key, "event_id": job.event["id"], "team_name": name, "leader_id": job.leader_id, "created_at": audit.now_ms()})
            return
        except DuplicateValue:
            other = store.one("Teams", [("team_key", "=", key)])
        state = settle_team(store, other) if other else "gone"
        if state == "committed":
            if other["leader_id"] == job.leader_id:
                if original := _by_key(store, job.key):
                    raise _Repeat(original)
                raise _already()
            raise ApiError(409, "team_name_taken", "Another team is using this name. Choose a different one.")
        if audit.now_ms() > job.deadline:
            raise _busy()
        if state == "working":
            time.sleep(random.uniform(0.05, 0.15))


def _undo(job: _Job) -> None:
    """Remove what a failed registration created. The team goes last: it is the lock on the rest."""
    try:
        if job.team:
            for row in _team_rows(job.store, job.team["id"], PENDING):
                job.store.delete("Registrations", row["id"])
        if job.answers_saved:
            response = job.store.one("FormResponses", [("registration_code", "=", job.code)])
            if response:
                job.store.delete("FormResponses", response["id"])
        if job.team:
            job.store.delete("Teams", job.team["id"])
    except Exception as err:  # leftovers are invisible and expire
        log.warning("registration cleanup incomplete event=%s error=%s", job.event["id"], type(err).__name__)


# --- Settling leftovers of a crash ----------------------------------------------------------------

def _team_rows(store: Store, team_id, *states: str) -> list[Row]:
    return store.find("Registrations", [("team_id", "=", team_id), ("status", "in", list(states))])


def _promote(store: Store, team_id) -> None:
    for row in _team_rows(store, team_id, PENDING):
        saved = store.update("Registrations", row["id"], {"status": CONFIRMED})
        if saved["active_key"].startswith("cancelled:"):  # cancelled between the read and the write
            store.update("Registrations", row["id"], {"status": CANCELLED})


def settle_team(store: Store, team: Row) -> str:
    """Finish or remove a team left half-saved. Returns committed, working or gone."""
    leader = _by_student(store, team["event_id"], team["leader_id"])
    if leader and leader["status"] == CONFIRMED and str(leader["team_id"]) == team["id"]:
        _promote(store, team["id"])
        return "committed"
    if audit.now_ms() - (team["created_at"] or 0) < HOLD_MS:
        return "working"
    for row in _team_rows(store, team["id"], PENDING):
        store.delete("Registrations", row["id"])
    if not _team_rows(store, team["id"], CONFIRMED, CANCELLED):  # a cancelled team keeps its name on record
        store.delete("Teams", team["id"])
    return "gone"


def settle_rows(store: Store, rows: list[Row]) -> set[int]:
    """Settle the teams behind any pending rows. Returns the team IDs still being saved."""
    working = set()
    for team_id in {r["team_id"] for r in rows if r["team_id"] and r["status"] == PENDING}:
        team = store.get("Teams", team_id)
        if team is not None:
            if settle_team(store, team) == "working":
                working.add(int(team_id))
            continue
        for row in rows:  # its team is already gone, so only age can tell
            if row["team_id"] == team_id and row["status"] == PENDING and audit.now_ms() - (row["created_at"] or 0) >= HOLD_MS:
                store.delete("Registrations", row["id"])
    return working


def settle_event(store: Store, event_id, skip: Row | None = None) -> set[int]:
    rows = store.find("Registrations", [("event_id", "=", event_id), ("status", "=", PENDING)])
    return settle_rows(store, [r for r in rows if not skip or str(r["team_id"]) != skip["id"]])


# --- Cancelling -----------------------------------------------------------------------------------

def _own(store: Store, user_id: str, registration_id: str) -> Row:
    row = store.get("Registrations", registration_id)
    if row and row["user_id"] == user_id and row["status"] == PENDING:
        settle_rows(store, [row])
        row = store.get("Registrations", registration_id)
    if row is None or row["user_id"] != user_id or row["status"] == PENDING:
        raise ApiError(404, "registration_not_found", "This registration could not be found.")
    return row


def _cancel_open(event: Row, now: int) -> bool:
    limit = event["starts_at"] if event["cancel_until"] is None else min(event["starts_at"], event["cancel_until"])
    return not event["cancelled"] and now < limit


def _release(store: Store, row: Row, now: int) -> Row:
    if row["seat_key"].startswith("cancelled:"):
        return store.update("Registrations", row["id"], {"status": CANCELLED})
    code, seat = row["registration_code"], row["seat_key"].rpartition(":")[2]
    return store.update("Registrations", row["id"], {
        "status": CANCELLED, "active_key": f"cancelled:{code}", "seat_key": f"cancelled:{code}:{seat}", "cancelled_at": now})


def cancel(store: Store, student: Identity, registration_id: str) -> Row:
    row = _own(store, student.user_id, registration_id)
    if row["status"] == CANCELLED:
        return row
    event, now = store.get("Events", row["event_id"]), audit.now_ms()
    team = store.get("Teams", row["team_id"]) if row["team_id"] else None
    if team and team["leader_id"] != student.user_id:
        raise ApiError(403, "team_leader_only", "Only your team leader can cancel the team's registration.")
    if not _cancel_open(event, now):
        raise ApiError(409, "cancellation_closed", "This registration can no longer be cancelled.")
    others = [r for r in _team_rows(store, team["id"], CONFIRMED, PENDING) if r["id"] != row["id"]] if team else []
    codes = [r["registration_code"] for r in [row, *others]]
    if store.one("Attendance", [("registration_code", "in", codes)]):
        raise ApiError(409, "attendance_marked", "Attendance has been marked, so this can't be cancelled.")
    # The leader goes last: until then the registration still shows as active, so a retry finishes the job.
    done = [_release(store, other, now) for other in others]
    if team:
        store.update("Teams", team["id"], {"team_key": f"cancelled:{team['id']}"})
    row = _release(store, row, now)
    for person in [row, *done]:
        _announce(store, person, event, "registration_cancelled", "Registration cancelled",
                  f"Your registration for {event['title']} was cancelled.")
    return row


def _announce(store: Store, row: Row, event: Row, kind: str, title: str, body: str) -> None:
    notifications.try_notify(store, row["user_id"], kind, title, body, event["id"], f"{kind}:{row['registration_code']}")


# --- What the student sees --------------------------------------------------------------------------

def fetch_in(store: Store, table: str, column: str, values, extra=()) -> list[Row]:
    """`find` for long ID lists, in chunks small enough for one query."""
    wanted = sorted({str(v) for v in values if v is not None})
    return [r for i in range(0, len(wanted), 100) for r in store.find(table, [(column, "in", wanted[i:i + 100]), *extra])]


def views(store: Store, rows: list[Row], now: int, events: dict[str, Row] | None = None) -> list[dict]:
    if events is None:
        events = {e["id"]: e for e in fetch_in(store, "Events", "id", [r["event_id"] for r in rows])}
    cards = event_cards(store, list(events.values()), now)
    team_ids = [r["team_id"] for r in rows if r["team_id"]]
    teams = {t["id"]: t for t in fetch_in(store, "Teams", "id", team_ids)}
    mates = fetch_in(store, "Registrations", "team_id", team_ids, [("status", "in", [CONFIRMED, CANCELLED])])
    people = profiles.by_users(store, [m["user_id"] for m in mates])
    codes = [r["registration_code"] for r in rows]
    marks = {a["registration_code"]: a["status"] for a in fetch_in(store, "Attendance", "registration_code", codes + [m["registration_code"] for m in mates])}
    certificates = {c["registration_code"]: c["certificate_code"] for c in fetch_in(
        store, "Certificates", "registration_code", codes, [("status", "=", "issued")])}
    result = []
    for row in rows:
        event, team = events.get(str(row["event_id"])), teams.get(str(row["team_id"]))
        if event is None:
            continue
        group = [m for m in mates if m["team_id"] == row["team_id"]] if team else []
        active, code = row["status"] == CONFIRMED, row["registration_code"]
        marked = code in marks or any(m["registration_code"] in marks for m in group)
        result.append({
            "id": row["id"], "code": code, "status": row["status"], "event": cards[event["id"]],
            "meetingLink": event["meeting_link"] or None if active else None, "createdAt": row["created_at"],
            "attendance": marks.get(code) if active else None,
            "canCancel": active and not marked and _cancel_open(event, now) and (not team or team["leader_id"] == row["user_id"]),
            "team": {"name": team["team_name"], "members": [
                {"email": people[m["user_id"]]["email"], "status": m["status"]} for m in group if m["user_id"] in people
            ]} if team else None,
            "certificateCode": certificates.get(code) if active else None,
        })
    return result


def list_mine(store: Store, user_id: str, tab: str | None, page: int, page_size: int) -> dict:
    where = [("user_id", "=", user_id)]
    rows = store.find("Registrations", where, order="-id")
    if any(r["status"] == PENDING for r in rows):
        settle_rows(store, rows)
        rows = store.find("Registrations", where, order="-id")
    now = audit.now_ms()
    events = {e["id"]: e for e in fetch_in(store, "Events", "id", [r["event_id"] for r in rows])}
    shown = []
    for row in rows:
        event = events.get(str(row["event_id"]))
        if event and row["status"] != PENDING:
            place = CANCELLED if row["status"] == CANCELLED else status.timing(event, now)
            if tab in (None, place):
                shown.append((event["starts_at"], row))
    shown.sort(key=lambda item: item[0], reverse=tab != "upcoming")
    part = [row for _, row in shown[(page - 1) * page_size:page * page_size]]
    used = {str(r["event_id"]) for r in part}
    return {"items": views(store, part, now, {k: e for k, e in events.items() if k in used}), "total": len(shown)}


def list_certificates(store: Store, user_id: str, page: int, page_size: int) -> dict:
    where = [("user_id", "=", user_id), ("status", "=", "issued")]
    rows = store.find("Certificates", where, order="-id", limit=page_size, offset=(page - 1) * page_size)
    events = {e["id"]: e for e in fetch_in(store, "Events", "id", [r["event_id"] for r in rows])}
    cards = event_cards(store, list(events.values()), audit.now_ms())
    items = [{"id": r["id"], "certificateCode": r["certificate_code"], "registrationCode": r["registration_code"],
              "event": cards[str(r["event_id"])], "issuedAt": r["issued_at"]} for r in rows if str(r["event_id"]) in cards]
    return {"items": items, "total": store.count("Certificates", where)}


def certificate_key(store: Store, user_id: str, certificate_id: str) -> str:
    row = store.get("Certificates", certificate_id)
    if row is None or row["user_id"] != user_id or row["status"] != "issued" or not row["object_key"]:
        raise ApiError(404, "certificate_not_found", "This certificate could not be found.")
    return row["object_key"]


# --- Calendar file ----------------------------------------------------------------------------------

def _escape(text: str) -> str:
    text = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", " ", re.sub(r"\r\n?", "\n", text))
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """At most 75 bytes per line, never splitting a character. Continuations start with a space."""
    parts, used = [""], 0
    for char in line:
        size = len(char.encode())
        if used + size > 75:
            parts.append(" ")
            used = 1
        parts[-1] += char
        used += size
    return "\r\n".join(parts)


def calendar(store: Store, student: Identity, registration_id: str) -> str:
    row, now = _own(store, student.user_id, registration_id), audit.now_ms()
    event = store.get("Events", row["event_id"])
    if row["status"] != CONFIRMED or status.timing(event, now) != "upcoming":
        raise ApiError(409, "calendar_unavailable", "Calendar files are available for upcoming registrations only.")

    def utc(ms: int) -> str:
        return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    notes = [f"Registration code: {row['registration_code']}"]
    if event["meeting_link"]:
        notes.append(f"Join: {event['meeting_link']}")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//RMKCET//Event Hub//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "BEGIN:VEVENT", f"UID:{row['registration_code']}@eventhub.rmkcet.ac.in", f"DTSTAMP:{utc(now)}",
        f"DTSTART:{utc(event['starts_at'])}", f"DTEND:{utc(event['ends_at'])}", f"SUMMARY:{_escape(event['title'])}",
        *([f"LOCATION:{_escape(event['venue'])}"] if event["venue"] else []),
        "DESCRIPTION:" + _escape("\n".join(notes)), "STATUS:CONFIRMED", "END:VEVENT", "END:VCALENDAR",
    ]
    return "".join(_fold(line) + "\r\n" for line in lines)
