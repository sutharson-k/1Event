"""Event function called by Catalyst Signals when Registrations or Events rows change.

The payload only says which row changed. Everything else is read again from the Data Store,
so late, repeated or out-of-order signals give the same result.
"""
import json
import re

from common import (
    Notifier, Store, add_time, confirmed_registrations, describe, format_time, log, mail_sender, now_ms, one_line, run,
    told_time, when_line,
)

CONFIRMED, SUBMITTED = "registration_confirmed", "event_submitted"
CANCELLED, RESCHEDULED = "event_cancelled", "event_rescheduled"
# Columns that exist in only one table. The documented payload does not name the table.
MARKERS = {
    "Registrations": {"seat_key", "active_key", "idempotency_key"},
    "Events": {"publication_status", "cancelled", "starts_at", "ends_at", "reg_opens_at", "reg_closes_at"},
}


def changed_rows(payload) -> list[tuple[str, str]]:
    """(table, ROWID) for each Registrations or Events row in a Signals payload, without repeats."""
    if isinstance(payload, (str, bytes)):
        payload = json.loads(payload)
    found, queue = {}, [payload]
    while queue:
        item = queue.pop(0)
        if isinstance(item, list):
            queue.extend(item)
        elif isinstance(item, dict):
            if re.fullmatch(r"\d{1,19}", str(item.get("ROWID", ""))):
                for table, markers in MARKERS.items():
                    if markers & item.keys():
                        found[table, str(item["ROWID"])] = None
            else:
                queue.extend(v for v in item.values() if isinstance(v, (dict, list)))
    return list(found)


class Handler:
    def __init__(self, app, now, sender):
        self.store = Store(app)
        self.now = now
        self.notifier = Notifier(app, self.store, sender, now)
        self.outbox: list[dict] = []

    def process(self, table, row_id):
        row = self.store.one(table, [("id", "=", row_id)])
        if row is None:
            return
        if table == "Registrations":
            self.registration(row)
        elif row["publication_status"] == "pending_approval" and not row["cancelled"]:
            self.submitted(row)
        elif row["publication_status"] == "published" and row["ends_at"] > self.now:
            self.cancelled(row) if row["cancelled"] else self.rescheduled(row)

    def _send(self, *args):
        row = self.notifier.create(*args)
        if row:
            self.outbox.append(row)
        return row

    def _told(self, event_id, kinds) -> dict[str, list[dict]]:
        by_user: dict[str, list[dict]] = {}
        for row in self.store.pages("Notifications", [("event_id", "=", event_id), ("kind", "in", kinds)]):
            by_user.setdefault(row["user_id"], []).append(row)
        return by_user

    def registration(self, reg):
        event = self.store.one("Events", [("id", "=", reg["event_id"])])
        if reg["status"] != "confirmed" or event is None or event["cancelled"]:
            return
        self.confirm(reg, event)

    def confirm(self, reg, event):
        """Write the confirmation, or complete the one the API wrote with the same key."""
        key = f"{CONFIRMED}:{reg['registration_code']}"
        if self._complete(key, event):
            return
        venue = f"\nWhere: {one_line(event['venue'])}" if event["venue"] else ""
        written = self._send(
            reg["user_id"], CONFIRMED, f"Registered: {event['title']}",
            f"Your place at {one_line(event['title'])} is confirmed.\n{when_line(event)}{venue}\n"
            f"Registration code: {reg['registration_code']}",
            event["id"], key,
        )
        if written is None:  # the API wrote it in the meantime
            self._complete(key, event)

    def _complete(self, key, event) -> bool:
        row = self.store.one("Notifications", [("dedupe_key", "=", key)])
        if row is None:
            return False
        if told_time(row) is None:
            add_time(self.store, row, event)
        self.outbox.append(row)
        return True

    def submitted(self, event):
        approvers = {
            r["user_id"] for r in self.store.pages("RoleAssignments", [("active", "=", True)])
            if r["role_name"] == "super_admin"
            or (r["role_name"] == "department_admin" and r["department_id"] == event["department_id"])
        }
        told = self._told(event["id"], [SUBMITTED])
        for user_id in sorted(approvers):
            unread = [r for r in told.get(user_id, []) if r["read_at"] is None]
            if unread:  # edits made while it waits for approval must not notify again
                self.outbox += unread
                continue
            self._send(
                user_id, SUBMITTED, f"Approval needed: {event['title']}",
                f"{one_line(event['title'])} was submitted for approval.\n{when_line(event)}",
                event["id"], f"{SUBMITTED}:{event['id']}:{event['updated_at']}:{user_id}",
            )

    def cancelled(self, event):
        told = self._told(event["id"], [CANCELLED])
        for user_id in dict.fromkeys(r["user_id"] for r in confirmed_registrations(self.store, event["id"])):
            if user_id in told:
                self.outbox += told[user_id]
                continue
            self._send(
                user_id, CANCELLED, f"Cancelled: {event['title']}",
                f"{one_line(event['title'])}, planned for {format_time(event['starts_at'])}, has been cancelled.",
                event["id"], f"{CANCELLED}:{event['id']}:{user_id}",
            )

    def rescheduled(self, event):
        """Compare the event's time with the time each student was last told."""
        told = self._told(event["id"], [CONFIRMED, RESCHEDULED])
        current = when_line(event)
        for reg in confirmed_registrations(self.store, event["id"]):
            rows = [r for r in told.get(reg["user_id"], []) if r["created_at"] >= reg["created_at"] and told_time(r)]
            if not rows:  # no time was ever stated: state the current one
                self.confirm(reg, event)
                continue
            old = max(rows, key=lambda r: int(r["id"]))
            if told_time(old) == current:
                self.outbox.append(old)
                continue
            # Keyed by the message it replaces, so A -> B -> A still notifies and repeats do not.
            self._send(
                reg["user_id"], RESCHEDULED, f"New time: {event['title']}",
                f"{one_line(event['title'])} has a new time.\n{current}\nEarlier: {told_time(old).removeprefix('When: ')}",
                event["id"], f"{RESCHEDULED}:{event['id']}:{old['id']}",
            )


def process_payload(app, payload, now, sender, has_time) -> bool:
    """False asks Signals to deliver the payload again."""
    rows = changed_rows(payload)
    handler_, ok = Handler(app, now, sender), True
    for table, row_id in rows:
        try:
            handler_.process(table, row_id)
        except Exception as err:
            log.error("signal row failed table=%s row=%s %s", table, row_id, describe(err))
            ok = False
    sent = handler_.notifier.deliver_all({r["id"]: r for r in handler_.outbox}.values(), has_time)
    log.info("signal rows=%s notifications=%s emails=%s ok=%s", len(rows), len(handler_.outbox), sent, ok)
    return ok


def handler(event, context):
    # The CLI template calls get_raw_data(); the help page lists get_data(). Accept either.
    read = getattr(event, "get_raw_data", None) or event.get_data
    run(context, lambda app, has_time: process_payload(app, read(), now_ms(), mail_sender(), has_time))
