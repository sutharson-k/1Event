"""Time-based event status, always computed on the server."""
from app.repositories.store import Row


def timing(event: Row, now: int) -> str:
    if event["cancelled"]:
        return "cancelled"
    if now < event["starts_at"]:
        return "upcoming"
    return "ongoing" if now < event["ends_at"] else "completed"


def registration(event: Row, seats_taken: int, now: int) -> str:
    if event["publication_status"] != "published" or timing(event, now) in ("cancelled", "completed"):
        return "closed"
    if now < event["reg_opens_at"]:
        return "not_yet_open"
    if now >= event["reg_closes_at"]:
        return "closed"
    return "full" if seats_taken >= event["capacity"] else "open"
