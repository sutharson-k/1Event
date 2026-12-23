"""The two home page slideshows."""
from app.permissions.policy import Actor
from app.repositories.store import Row, Store
from app.schemas.slideshow import SlideshowIn
from app.services import audit, status
from app.services.events import by_timing, cards, departments, find_in, invalid, is_public, media_json

DEFAULTS = {"autoplay": True, "interval_ms": 5000}


def _settings(store: Store, name: str) -> dict:
    row = store.one("SlideshowSettings", [("slideshow", "=", name)]) or DEFAULTS
    return {"autoplay": bool(row["autoplay"]), "intervalMs": min(15000, max(3000, row["interval_ms"]))}


def _items(store: Store, name: str) -> list[Row]:
    rows = store.find("SlideshowItems", [("slideshow", "=", name)])
    return sorted(rows, key=lambda r: (r["display_order"] or 0, int(r["id"])))


def home(store: Store) -> dict:
    now = audit.now_ms()
    active = departments(store, True)
    hero_all, past_all = _items(store, "hero"), _items(store, "past")
    hero, past = ([i for i in items if (i["visible_from"] is None or i["visible_from"] <= now)
                   and (i["visible_until"] is None or now < i["visible_until"])] for items in (hero_all, past_all))
    events = {int(e["id"]): e for e in find_in(store, "Events", "id", [i["event_id"] for i in hero + past]) if is_public(e, active)}
    photos = {int(m["id"]): m for m in find_in(store, "EventMedia", "id", [i["media_id"] for i in hero + past])
              if m["approval_status"] == "approved"}

    def timing(item):
        event = events.get(item["event_id"])
        return status.timing(event, now) if event else None

    hero = [i for i in hero if timing(i) in ("upcoming", "ongoing")]
    if not hero_all:
        featured = store.find("Events", [("featured", "=", True), ("publication_status", "=", "published"), *by_timing("upcoming")],
                              order="starts_at", limit=10)
        for e in (e for e in featured if e["department_id"] in active):
            events[int(e["id"])] = e
            hero.append({"event_id": int(e["id"]), "media_id": None, "caption": None, "focal_x": None, "focal_y": None})
    past = [i for i in past if timing(i) == "completed" and _belongs(photos.get(i["media_id"]), i["event_id"], "gallery")]

    used = {i["event_id"] for i in hero + past}
    card = {int(c["id"]): c for c in cards(store, [e for key, e in events.items() if key in used])}

    def hero_slide(i):
        photo = photos.get(i["media_id"])
        poster = media_json(photo) if _belongs(photo, i["event_id"]) else card[i["event_id"]]["poster"]
        return {"event": card[i["event_id"]], "poster": poster, "caption": i["caption"], **_focus(i)}

    return {
        "hero": {**_settings(store, "hero"), "slides": [hero_slide(i) for i in hero]},
        "past": {**_settings(store, "past"),
                 "slides": [{"event": card[i["event_id"]], "photo": media_json(photos[i["media_id"]])} for i in past]},
    }


def _focus(item: Row) -> dict:
    return {"focalX": 0.5 if item["focal_x"] is None else item["focal_x"], "focalY": 0.5 if item["focal_y"] is None else item["focal_y"]}


def _belongs(media: Row | None, event_id: int, kind: str | None = None) -> bool:
    return media is not None and media["event_id"] == event_id and (kind is None or media["kind"] == kind)


def configuration(store: Store, name: str) -> dict:
    return {**_settings(store, name), "items": [{
        "eventId": str(i["event_id"]), "mediaId": str(i["media_id"]) if i["media_id"] else None, "caption": i["caption"],
        **_focus(i), "visibleFrom": i["visible_from"], "visibleUntil": i["visible_until"],
    } for i in _items(store, name)]}


def configure(store: Store, actor: Actor, name: str, body: SlideshowIn) -> None:
    now = audit.now_ms()
    active = departments(store, True)
    current = {i["item_key"]: i for i in _items(store, name)}
    events = {int(e["id"]): e for e in find_in(store, "Events", "id", [i.event_id for i in body.items])}
    media = {int(m["id"]): m for m in find_in(store, "EventMedia", "id", [i.media_id for i in body.items])}
    wanted: dict[str, Row] = {}
    for position, item in enumerate(body.items):
        event_id = int(item.event_id)
        media_id = int(item.media_id) if item.media_id else None
        key = f"{name}:{event_id}:{media_id or 0}"
        if key in wanted:
            raise invalid("items", "The same slide is listed twice.")
        event, photo = events.get(event_id), media.get(media_id)
        # A slide saved earlier may since have ended; it is hidden, and must not block saving the rest.
        if key not in current:
            if not is_public(event, active):
                raise invalid("items", "Slides can only use published events.")
            timing = status.timing(event, now)
            if name == "hero" and timing not in ("upcoming", "ongoing"):
                raise invalid("items", "The main slideshow can only use upcoming or ongoing events.")
            if name == "past" and (timing != "completed" or photo is None):
                raise invalid("items", "Past slides need a gallery photo from a completed event.")
            if media_id and not (_belongs(photo, event_id, "gallery" if name == "past" else None)
                                 and photo["approval_status"] == "approved"):
                raise invalid("items", "Choose an approved image that belongs to the event.")
        if None not in (item.visible_from, item.visible_until) and item.visible_until <= item.visible_from:
            raise invalid("items", "A slide must stop showing after it starts.")
        wanted[key] = {"item_key": key, "slideshow": name, "event_id": event_id, "media_id": media_id,
                       "display_order": position, "focal_x": item.focal_x, "focal_y": item.focal_y, "caption": item.caption,
                       "visible_from": item.visible_from, "visible_until": item.visible_until}
    for key, row in wanted.items():
        if key in current:
            store.update("SlideshowItems", current[key]["id"], row)
        else:
            store.insert("SlideshowItems", row)
    for key in set(current) - set(wanted):
        store.delete("SlideshowItems", current[key]["id"])
    values = {"slideshow": name, "autoplay": body.autoplay, "interval_ms": body.interval_ms,
              "updated_by": actor.user_id, "updated_at": now}
    row = store.one("SlideshowSettings", [("slideshow", "=", name)])
    if row:
        store.update("SlideshowSettings", row["id"], values)
    else:
        store.insert("SlideshowSettings", values)
    audit.record(store, actor, "slideshow.updated", "slideshow", name, None, {"slides": len(wanted)})
