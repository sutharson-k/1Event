"""Shared by the notifications, reminders and certificates functions.

Edit functions/_shared/common.py, then run `python functions/sync_shared.py`. The other copies are generated.
"""
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone

# The SDK reads this once, on import, and defaults to the US storage domain. Its name is reserved,
# so it can't be set as a function environment variable.
os.environ.setdefault("X_ZOHO_STRATUS_RESOURCE_SUFFIX", ".zohostratus.in")

import zcatalyst_sdk  # noqa: E402
from zcatalyst_sdk.exceptions import CatalystAPIError  # noqa: E402

log = logging.getLogger()

PAGE = 300  # ZCQL returns at most 300 rows per query
IN_LIMIT = 100  # values per "in" filter
MAX_ATTEMPTS = 5
MINUTE = 60_000
HOUR = 60 * MINUTE
DAY = 24 * HOUR
IST = timezone(timedelta(hours=5, minutes=30))
ADDRESS = re.compile(r"[^\s@,;<>\"]+@[^\s@,;<>\"]+")  # one address: the SDK joins lists with commas

# Only the columns these functions need. b = bigint/int, f = boolean, s = text.
COLUMNS = {
    "Events": {
        "title": "s", "department_id": "b", "publication_status": "s", "cancelled": "f", "starts_at": "b", "ends_at": "b",
        "venue": "s", "reg_opens_at": "b", "reg_closes_at": "b", "capacity": "b", "eligibility": "s",
        "certificate_enabled": "f", "updated_at": "b",
    },
    "Registrations": {
        "registration_code": "s", "event_id": "b", "user_id": "s", "status": "s", "created_at": "b", "cancelled_at": "b",
    },
    "UserProfiles": {"user_id": "s", "email": "s", "full_name": "s", "department_id": "b", "study_year": "b"},
    "RoleAssignments": {"user_id": "s", "email": "s", "role_name": "s", "department_id": "b", "active": "f"},
    "Attendance": {"registration_code": "s", "event_id": "b", "user_id": "s", "status": "s"},
    "Notifications": {
        "dedupe_key": "s", "user_id": "s", "event_id": "b", "kind": "s", "title": "s", "body": "s", "read_at": "b",
        "delivery_status": "s", "attempts": "b", "created_at": "b",
    },
    "Certificates": {
        "certificate_code": "s", "registration_code": "s", "user_id": "s", "event_id": "b", "object_key": "s",
        "status": "s", "issued_at": "b",
    },
}
OPERATORS = {"=", "!=", "<", "<=", ">", ">=", "in"}


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def format_time(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, IST).strftime("%d %b %Y, %I:%M %p IST")


def when_line(event) -> str:
    """The line that tells a student the time. It is also how a later change of time is noticed."""
    return f"When: {format_time(event['starts_at'])} to {format_time(event['ends_at'])}"


def told_time(row) -> str | None:
    """The `when_line` inside a notification, if it has one."""
    return next((line for line in (row["body"] or "").splitlines() if line.startswith("When: ")), None)


def one_line(text) -> str:
    return " ".join(str(text or "").split())


def describe(err: Exception) -> str:
    """What failed and where. The message is left out because it can contain addresses or row data."""
    code = str(getattr(err, "code", "") or "")
    trace = err.__traceback__
    while trace and trace.tb_next:
        trace = trace.tb_next
    where = f"{os.path.basename(trace.tb_frame.f_code.co_filename)}:{trace.tb_lineno}" if trace else "?"
    return f"{type(err).__name__} code={code if re.fullmatch(r'[A-Za-z0-9_-]{1,60}', code) else '-'} at={where}"


class DuplicateValue(Exception):
    """A unique column already holds this value."""


def _coerce(kind, value):
    if value is None or (kind == "b" and value == ""):
        return None
    if kind == "b":
        return int(value)
    if kind == "f":
        return value if isinstance(value, bool) else str(value).lower() == "true"
    return str(value)


def _literal(kind, value) -> str:
    """Render a ZCQL literal. Text that could end a string is refused, not escaped."""
    value = _coerce(kind, value)
    if value is None:
        raise ValueError("Null is not supported in filters")
    if kind == "f":
        return "true" if value else "false"
    if kind == "b":
        return str(value)
    if not re.fullmatch(r"[\w @.:+|/-]*", value, re.ASCII):
        raise ValueError("Unsupported characters in filter value")
    return f"'{value}'"


class Store:
    """Reads and writes rows as dicts, with the ROWID as the string `id`."""

    def __init__(self, app):
        self._app = app

    def pages(self, table, where=()):
        """Yield every matching row in ROWID order. Continues after the last ROWID, so writes meanwhile skip nothing."""
        columns = COLUMNS[table]
        parts = []
        for name, op, value in where:
            if op not in OPERATORS:
                raise ValueError(f"Unsupported operator {op}")
            kind = "b" if name == "id" else columns[name]
            field = f"{table}.{'ROWID' if name == 'id' else name}"
            if op == "in":
                if not value:
                    return
                parts.append(f"{field} in ({', '.join(_literal(kind, v) for v in value)})")
            else:
                parts.append(f"{field} {op} {_literal(kind, value)}")
        names = ", ".join(f"{table}.{n}" for n in ("ROWID", *columns))
        last = 0
        while True:
            filters = " AND ".join([*parts, f"{table}.ROWID > {last}"])
            batch = self._app.zcql().execute_query(
                f"SELECT {names} FROM {table} WHERE {filters} ORDER BY {table}.ROWID ASC LIMIT 0,{PAGE}"
            ) or []
            for item in batch:
                raw = item[table]
                yield {"id": str(raw["ROWID"]), **{n: _coerce(kind, raw.get(n)) for n, kind in columns.items()}}
            if len(batch) < PAGE:
                return
            last = int(batch[-1][table]["ROWID"])

    def find(self, table, where=()):
        return list(self.pages(table, where))

    def find_in(self, table, column, values, where=()):
        """`find` for any number of values."""
        values = sorted(set(values))
        return [
            row for start in range(0, len(values), IN_LIMIT)
            for row in self.pages(table, [(column, "in", values[start:start + IN_LIMIT]), *where])
        ]

    def one(self, table, where):
        return next(self.pages(table, where), None)

    def insert(self, table, values):
        """Insert and return the row's ID. Raises DuplicateValue if a unique column clashes."""
        clean = {n: _coerce(COLUMNS[table][n], v) for n, v in values.items() if v is not None}
        try:
            return str(self._app.datastore().table(table).insert_row(clean)["ROWID"])
        except CatalystAPIError as err:
            if "DUPLICATE" in str(err.code).upper():
                raise DuplicateValue(table) from None
            raise

    def update(self, table, row_id, values):
        clean = {n: _coerce(COLUMNS[table][n], v) for n, v in values.items()}
        self._app.datastore().table(table).update_row({"ROWID": str(row_id), **clean})


def mail_sender(env=os.environ) -> str | None:
    """The approved sender, or None while email is off."""
    sender = (env.get("MAIL_FROM") or "").strip()
    return sender if env.get("MAIL_ENABLED") == "1" and ADDRESS.fullmatch(sender) else None


class Notifier:
    """Writes in-app notifications once each, and emails them when email is on.

    delivery_status: in_app (no email wanted), pending, sent, failed (retried up to MAX_ATTEMPTS), expired.
    """

    def __init__(self, app, store: Store, sender: str | None, now: int):
        self._app, self._store, self.sender, self._now = app, store, sender, now
        self._addresses: dict[str, str] = {}

    def create(self, user_id, kind, title, body, event_id, dedupe_key, email=True) -> dict | None:
        """Return the new row, or None if this notification already exists."""
        row = {
            "dedupe_key": dedupe_key, "user_id": user_id, "event_id": event_id, "kind": kind,
            "title": one_line(title)[:200], "body": body[:10000], "attempts": 0, "created_at": self._now,
            "delivery_status": "pending" if email and self.sender else "in_app",
        }
        try:
            return {**row, "id": self._store.insert("Notifications", row)}
        except DuplicateValue:
            return None

    def deliver_all(self, rows, has_time) -> int:
        """Email what is still owed. Anything left stays pending or failed for the reminders job."""
        rows = [r for r in rows if self.owed(r)]
        self._load_addresses({r["user_id"] for r in rows})
        sent = 0
        for row in rows:
            if not has_time():
                break
            sent += self._deliver(row)
        return sent

    def owed(self, row) -> bool:
        return bool(self.sender) and row["delivery_status"] in ("pending", "failed") and (row["attempts"] or 0) < MAX_ATTEMPTS

    def _load_addresses(self, user_ids):
        # Profiles are loaded last, so a verified student address wins.
        for table in ("RoleAssignments", "UserProfiles"):
            for row in self._store.find_in(table, "user_id", user_ids):
                if ADDRESS.fullmatch(row["email"] or ""):
                    self._addresses[row["user_id"]] = row["email"]

    def _deliver(self, row) -> bool:
        attempts = (row["attempts"] or 0) + 1
        try:
            # Counted before sending, so a crash can't repeat the same email without limit.
            self._store.update("Notifications", row["id"], {"attempts": attempts, "delivery_status": "failed"})
            address = self._addresses.get(row["user_id"])
            if address is None:
                raise LookupError
            self._app.email().send_mail({
                "from_email": self.sender, "to_email": [address], "subject": row["title"],
                "content": row["body"] or row["title"], "html_mode": False,
            })
            self._store.update("Notifications", row["id"], {"delivery_status": "sent"})
            return True
        except Exception as err:
            log.warning("email failed notification=%s attempt=%s %s", row["id"], attempts, describe(err))
            return False


def add_time(store: Store, row, event) -> None:
    """The API's confirmations don't state the time. Add it, so a change can be noticed later."""
    row["body"] = f"{row['body'] or ''}\n{when_line(event)}".strip()
    store.update("Notifications", row["id"], {"body": row["body"]})


def confirmed_registrations(store: Store, event_id) -> list[dict]:
    return store.find("Registrations", [("event_id", "=", event_id), ("status", "=", "confirmed")])


def run(context, work) -> None:
    """Run work(app, has_time) -> bool and tell Catalyst how it ended. Work may safely run again after a failure."""
    try:
        def has_time():
            return context.get_remaining_execution_time_ms() > MINUTE

        done = work(zcatalyst_sdk.initialize(scope="admin"), has_time)
    except Exception as err:
        log.error("run failed %s", describe(err))
        done = False
    if done:
        context.close_with_success()
    else:
        context.close_with_failure()
