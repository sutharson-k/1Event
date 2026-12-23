"""Who registered, the CSV export, and attendance."""
import csv
import io
import json
import re
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

from app.errors import ApiError
from app.permissions.policy import Actor
from app.repositories.store import DuplicateValue, Row, Store
from app.schemas.admin_registrations import Mark
from app.services import audit, forms, profiles
from app.services.registration import CANCELLED, CONFIRMED, fetch_in, settle_event

EARLY_MS = 60 * 60 * 1000
IST = timezone(timedelta(hours=5, minutes=30))
_FORMULA = re.compile(r"\s*[=+\-@＝＋－＠]|\s*?[\t\r]")


def _roster(store: Store, rows: list[Row]) -> list[dict]:
    """Mobile numbers are left out on purpose: running an event does not need them."""
    people = profiles.by_users(store, [r["user_id"] for r in rows])
    departments = {d["id"]: d for d in fetch_in(store, "Departments", "id", [p["department_id"] for p in people.values()])}
    teams = {t["id"]: t for t in fetch_in(store, "Teams", "id", [r["team_id"] for r in rows])}
    # A team shares the answers its leader gave, which are stored under the leader's code.
    codes = [r["registration_code"] for r in rows]
    marks = {a["registration_code"]: a["status"] for a in fetch_in(store, "Attendance", "registration_code", codes)}
    answers = {a["registration_code"]: json.loads(a["answers"]) for a in fetch_in(store, "FormResponses", "registration_code", codes)}
    result = []
    for row in rows:
        person, team = people.get(row["user_id"], {}), teams.get(str(row["team_id"]))
        department = departments.get(str(person.get("department_id")))
        code = row["registration_code"]
        result.append({
            "id": row["id"], "code": code, "status": row["status"], "createdAt": row["created_at"], "cancelledAt": row["cancelled_at"],
            "student": {
                "fullName": person.get("full_name"), "email": person.get("email"), "registerNumber": person.get("register_number"),
                "department": department["code"] if department else None, "studyYear": person.get("study_year"),
                "section": person.get("section_name"),
            },
            "team": {"name": team["team_name"], "isLeader": team["leader_id"] == row["user_id"]} if team else None,
            "attendance": marks.get(code) if row["status"] == CONFIRMED else None, "answers": answers.get(code, {}),
        })
    return result


def list_registrations(store: Store, event: Row, state: str | None, page: int, page_size: int) -> dict:
    settle_event(store, event["id"])
    where = [("event_id", "=", event["id"]), ("status", "in", [state] if state else [CONFIRMED, CANCELLED])]
    rows = store.find("Registrations", where, limit=page_size, offset=(page - 1) * page_size)
    return {"items": _roster(store, rows), "total": store.count("Registrations", where)}


def safe_cell(value) -> str:
    """Text that a spreadsheet would run as a formula gets a leading apostrophe."""
    if isinstance(value, list):
        value = "; ".join(map(str, value))
    text = "" if value is None else ("Yes" if value else "No") if isinstance(value, bool) else str(value)
    return f"'{text}" if _FORMULA.match(text) else text


def export_csv(store: Store, actor: Actor, event: Row) -> Iterator[str]:
    """Audited before the first byte leaves, so no export goes unrecorded."""
    settle_event(store, event["id"])
    versions = store.find("FormVersions", [("event_id", "=", event["id"])], order="version_number")
    labels = {f["key"]: f["label"] for v in versions for f in forms.fields_of(v)}  # newest label wins
    audit.record(store, actor, "registrations.export", "event", event["id"], event["department_id"])
    return _csv_chunks(store, event, labels)


def _csv_chunks(store: Store, event: Row, labels: dict[str, str]) -> Iterator[str]:
    buffer = io.StringIO()
    writer = csv.writer(buffer)

    def flush() -> str:
        text = buffer.getvalue()
        buffer.seek(0)
        buffer.truncate()
        return text

    writer.writerow([
        "Code", "Status", "Registered at (IST)", "Name", "Register number", "Department", "Year", "Section", "Email",
        "Team", "Attendance", *map(safe_cell, labels.values())])
    yield "\ufeff" + flush()  # the mark makes Excel read UTF-8
    last = 0
    while rows := store.find("Registrations", [
            ("event_id", "=", event["id"]), ("status", "in", [CONFIRMED, CANCELLED]), ("id", ">", last)], limit=200):
        last = rows[-1]["id"]
        for item in _roster(store, rows):
            who = item["student"]
            when = datetime.fromtimestamp((item["createdAt"] or 0) / 1000, IST).strftime("%Y-%m-%d %H:%M")
            writer.writerow([safe_cell(v) for v in (
                item["code"], item["status"], when, who["fullName"], who["registerNumber"], who["department"], who["studyYear"],
                who["section"], who["email"], item["team"] and item["team"]["name"], item["attendance"],
                *(item["answers"].get(key) for key in labels))])
        yield flush()


def mark(store: Store, actor: Actor, event: Row, marks: list[Mark]) -> dict:
    now = audit.now_ms()
    if event["publication_status"] != "published" or event["cancelled"]:
        raise ApiError(409, "attendance_unavailable", "Attendance can be marked for published events only.")
    if now < event["starts_at"] - EARLY_MS:
        raise ApiError(409, "attendance_not_open", "Attendance opens one hour before the event starts.")
    settle_event(store, event["id"])
    wanted = {m.registration_code: m.status for m in marks}
    confirmed = [("event_id", "=", event["id"]), ("status", "=", CONFIRMED)]
    rows = {r["registration_code"]: r for r in fetch_in(store, "Registrations", "registration_code", wanted, confirmed)}
    unknown = {f"marks.{i}.registrationCode": "No confirmed registration for this event has this code."
               for i, m in enumerate(marks) if m.registration_code not in rows}
    if unknown:
        raise forms.field_errors(unknown)
    saved = {a["registration_code"]: a for a in fetch_in(store, "Attendance", "registration_code", wanted)}
    changes = {c: s for c, s in wanted.items() if c not in saved or saved[c]["status"] != s}
    if changes:  # recorded first, so a failure halfway leaves no unexplained mark
        audit.record(store, actor, "attendance.mark", "event", event["id"], event["department_id"], {"marks": changes})
    for code, state in changes.items():
        values = {"status": state, "marked_by": actor.user_id, "marked_at": now}
        row = saved.get(code)
        if row is None:
            try:
                row = store.insert("Attendance", {
                    "registration_code": code, "event_id": event["id"], "user_id": rows[code]["user_id"], **values})
            except DuplicateValue:  # someone else marked it just now; the later mark wins
                row = store.one("Attendance", [("registration_code", "=", code)])
                store.update("Attendance", row["id"], values)
        else:
            store.update("Attendance", row["id"], values)
        if store.get("Registrations", rows[code]["id"])["status"] != CONFIRMED:  # cancelled meanwhile
            store.delete("Attendance", row["id"])
    return {"items": [{"registrationCode": c, "status": s} for c, s in wanted.items()], "total": len(wanted)}
