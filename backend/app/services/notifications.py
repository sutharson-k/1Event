"""In-app notifications. Safe to repeat: each has a unique dedupe key."""
import hashlib
import logging

from app.errors import ApiError
from app.repositories.store import DuplicateValue, Row, Store
from app.services import audit

log = logging.getLogger("eventhub")


def notify(store: Store, user_id: str, kind: str, title: str, body: str, event_id: str | int | None, dedupe_key: str) -> bool:
    """Create a notification once. Returns False if it already existed."""
    try:
        store.insert("Notifications", {
            "dedupe_key": dedupe_key, "user_id": user_id, "event_id": event_id, "kind": kind, "title": title[:200],
            "body": body[:10000], "delivery_status": "pending", "attempts": 0, "created_at": audit.now_ms(),
        })
        return True
    except DuplicateValue:
        return False


def try_notify(store: Store, *args) -> bool:
    """`notify` for use after the real work is saved: a failure is logged, never raised."""
    try:
        return notify(store, *args)
    except Exception as err:
        log.warning("notification failed kind=%s error=%s", args[1], type(err).__name__)
        return False


def notify_event_registrants(store: Store, event: Row, kind: str, title: str, body: str) -> int:
    """Tell everyone with a confirmed registration. Repeating the same message sends nothing new."""
    digest = hashlib.sha256(f"{title}\n{body}".encode()).hexdigest()[:16]
    rows = store.find("Registrations", [("event_id", "=", event["id"]), ("status", "=", "confirmed")])
    return sum(
        try_notify(store, user_id, kind, title, body, event["id"], f"{kind}:{event['id']}:{user_id}:{digest}")
        for user_id in dict.fromkeys(r["user_id"] for r in rows)
    )


def _view(row: Row) -> dict:
    return {
        "id": row["id"], "kind": row["kind"], "title": row["title"], "body": row["body"] or "",
        "eventId": str(row["event_id"]) if row["event_id"] else None, "createdAt": row["created_at"], "readAt": row["read_at"],
    }


def list_for(store: Store, user_id: str, page: int, page_size: int) -> dict:
    where = [("user_id", "=", user_id)]
    rows = store.find("Notifications", where, order="-id", limit=page_size, offset=(page - 1) * page_size)
    return {"items": [_view(r) for r in rows], "total": store.count("Notifications", where)}


def mark_read(store: Store, user_id: str, notification_id: str) -> dict:
    row = store.get("Notifications", notification_id)
    if row is None or row["user_id"] != user_id:
        raise ApiError(404, "notification_not_found", "This notification could not be found.")
    if row["read_at"] is None:
        row = store.update("Notifications", row["id"], {"read_at": audit.now_ms()})
    return _view(row)
