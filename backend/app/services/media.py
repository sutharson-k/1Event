"""Event images: checking, resizing, approval and serving."""
import io
import logging
import secrets

from PIL import Image, ImageOps

from app.errors import ApiError
from app.permissions.policy import Actor, can_on_event, forbidden, load_event
from app.repositories.storage import Storage
from app.repositories.store import Row, Store
from app.schemas.media import MediaPatch
from app.services import audit
from app.services.events import conflict, departments, find_in, invalid, is_public, media_json, preview_allowed, visible_events

log = logging.getLogger("eventhub")
MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000
SIZES = {"display": 1920, "thumb": 480}


def _not_found() -> ApiError:
    return ApiError(404, "media_not_found", "This image could not be found.")


def process(data: bytes) -> tuple[dict[str, bytes], int, int]:
    """Decode an upload and re-encode it without metadata. Returns the files and the display size."""
    if len(data) > MAX_BYTES:
        raise ApiError(413, "file_too_large", "Images must be 10 MB or smaller.")
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as source:
            if source.width * source.height > MAX_PIXELS:
                raise ApiError(422, "image_too_large", "This image has too many pixels. Use a smaller one.")
            source.draft("RGB", (SIZES["display"], SIZES["display"]))
            image = ImageOps.exif_transpose(source)
            alpha = image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info
            pixels = image.convert("RGBA" if alpha else "RGB")
    except (Image.DecompressionBombError, OSError, ValueError, SyntaxError, EOFError):
        raise ApiError(422, "invalid_image", "Upload a JPEG, PNG or WebP image.") from None
    pixels.info = {}
    files, size = {}, (0, 0)
    for name, edge in SIZES.items():
        copy = pixels.copy()
        copy.thumbnail((edge, edge), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        copy.save(out, "WEBP", quality=82, exif=b"", icc_profile=b"", xmp=b"")
        files[name] = out.getvalue()
        size = copy.size if name == "display" else size
    return files, *size


def staff_json(media: Row) -> dict:
    return {**media_json(media, True), "eventId": str(media["event_id"]), "kind": media["kind"],
            "approvalStatus": media["approval_status"], "displayOrder": media["display_order"],
            "isCover": bool(media["is_cover"]), "uploadedBy": media["uploaded_by"], "createdAt": media["created_at"]}


def _discard(storage: Storage, *keys: str | None) -> None:
    for key in filter(None, keys):
        try:
            storage.delete(key)
        except ApiError:
            log.warning("could not delete a stored image")


def upload(store: Store, storage: Storage, actor: Actor, event: Row, kind: str, data: bytes) -> Row:
    if event["publication_status"] == "archived":
        raise conflict("event_closed", "Archived events can't be changed.")
    files, width, height = process(data)
    keys = {name: f"events/{event['id']}/{secrets.token_hex(20)}.webp" for name in files}
    manager = can_on_event(actor, store, event, "approve_media")
    try:
        for name, content in files.items():
            storage.put(keys[name], content, "image/webp")
        media = store.insert("EventMedia", {
            # object_key never leaves the server; it signs staff preview links.
            "event_id": event["id"], "kind": kind, "object_key": secrets.token_hex(32),
            "thumb_key": keys["thumb"], "display_key": keys["display"], "content_type": "image/webp",
            "width": width, "height": height, "is_cover": False, "uploaded_by": actor.user_id,
            "alt_text": f"Poster for {event['title']}" if kind == "poster" else None,
            "approval_status": "approved" if kind == "poster" and manager else "pending",
            "display_order": store.count("EventMedia", [("event_id", "=", event["id"]), ("kind", "=", kind)]),
            "created_at": audit.now_ms(),
        })
    except Exception:
        _discard(storage, *keys.values())
        raise
    # A coordinator's poster is approved with the event. Once the event is under review or
    # public, a new one waits for its own approval and the current poster stays.
    if kind == "poster" and (manager or event["publication_status"] in ("draft", "rejected")):
        _use_poster(store, event, media)
    audit.record(store, actor, "media.uploaded", "media", media["id"], event["department_id"],
                 {"eventId": event["id"], "kind": kind})
    return media


def _use_poster(store: Store, event: Row, media: Row) -> None:
    previous = event["poster_media_id"]
    store.update("Events", event["id"], {"poster_media_id": media["id"], "updated_at": audit.now_ms()})
    if previous and str(previous) != media["id"] and store.get("EventMedia", previous):
        store.update("EventMedia", previous, {"approval_status": "unpublished"})


def load(actor: Actor, store: Store, media_id: str, action: str) -> tuple[Row, Row]:
    media = store.get("EventMedia", media_id)
    if media is None:
        raise _not_found()
    try:
        return media, load_event(actor, store, media["event_id"], action)
    except ApiError as err:
        raise (_not_found() if err.status == 404 else err) from None


def _require_changeable(store: Store, actor: Actor, event: Row, media: Row) -> None:
    """Coordinators may only touch images nobody has approved yet."""
    if media["approval_status"] not in ("pending", "rejected") and not can_on_event(actor, store, event, "approve_media"):
        raise forbidden()


def listing(store: Store, actor: Actor, event_id: str | None, status: str | None) -> list[Row]:
    where = [("approval_status", "=", status)] if status else []
    if event_id:
        load_event(actor, store, event_id, "view")
        rows = store.find("EventMedia", [("event_id", "=", event_id), *where])
        return sorted(rows, key=lambda m: (m["kind"], m["display_order"] or 0, int(m["id"])))
    if actor.is_super:
        return store.find("EventMedia", where, order="-created_at")
    rows = find_in(store, "EventMedia", "event_id", [e["id"] for e in visible_events(store, actor)], where)
    return sorted(rows, key=lambda m: m["created_at"] or 0, reverse=True)


def update(store: Store, actor: Actor, event: Row, media: Row, body: MediaPatch) -> Row:
    _require_changeable(store, actor, event, media)
    values = body.model_dump(exclude_unset=True)
    if "alt_text" in values and not values["alt_text"] and media["approval_status"] == "approved":
        raise invalid("alt_text", "Approved images need alternative text.")
    if values.get("is_cover", False) is None:
        values.pop("is_cover")
    if values.get("is_cover"):
        if media["kind"] != "gallery":
            raise invalid("is_cover", "Only a gallery photo can be the cover.")
        for other in store.find("EventMedia", [("event_id", "=", event["id"]), ("is_cover", "=", True)]):
            if other["id"] != media["id"]:
                store.update("EventMedia", other["id"], {"is_cover": False})
    if not values:
        return media
    updated = store.update("EventMedia", media["id"], values)
    audit.record(store, actor, "media.updated", "media", media["id"], event["department_id"], {"fields": sorted(values)})
    return updated


def _release_poster(store: Store, event: Row, media: Row) -> None:
    if str(event["poster_media_id"]) == media["id"]:
        store.update("Events", event["id"], {"poster_media_id": None})


def review(store: Store, actor: Actor, event: Row, media: Row, decision: str) -> Row:
    """`decision` is the resulting status: approved, rejected or unpublished."""
    if decision == "approved" and not media["alt_text"]:
        raise conflict("alt_text_required", "Add alternative text before approving this image.")
    if decision == "rejected" and media["approval_status"] != "pending":
        raise conflict("wrong_status", "Only a pending image can be rejected.")
    if decision == "unpublished" and media["approval_status"] != "approved":
        raise conflict("wrong_status", "Only an approved image can be unpublished.")
    updated = store.update("EventMedia", media["id"], {"approval_status": decision})
    if decision != "approved":
        _release_poster(store, event, media)
    elif media["kind"] == "poster":
        _use_poster(store, event, media)
    audit.record(store, actor, f"media.{decision}", "media", media["id"], event["department_id"], {"eventId": event["id"]})
    return updated


def delete(store: Store, storage: Storage, actor: Actor, event: Row, media: Row) -> None:
    _require_changeable(store, actor, event, media)
    _release_poster(store, event, media)
    for item in store.find("SlideshowItems", [("media_id", "=", media["id"])]):
        if item["slideshow"] == "past":  # a past slide is its photo; a hero slide falls back to the poster
            store.delete("SlideshowItems", item["id"])
        else:
            store.update("SlideshowItems", item["id"], {"media_id": None})
    store.delete("EventMedia", media["id"])
    audit.record(store, actor, "media.deleted", "media", media["id"], event["department_id"], {"eventId": event["id"]})
    _discard(storage, media["thumb_key"], media["display_key"])


def reorder(store: Store, actor: Actor, event: Row, ids: list[str]) -> None:
    rows = {m["id"]: m for m in store.find("EventMedia", [("event_id", "=", event["id"]), ("kind", "=", "gallery")])}
    if len(ids) != len(set(ids)) or set(ids) != set(rows):
        raise invalid("ids", "List every gallery photo of this event once.")
    for position, media_id in enumerate(ids):
        if rows[media_id]["display_order"] != position:
            store.update("EventMedia", media_id, {"display_order": position})
    audit.record(store, actor, "media.reordered", "event", event["id"], event["department_id"])


def gallery(store: Store, event: Row) -> list[Row]:
    rows = store.find("EventMedia", [("event_id", "=", event["id"]), ("kind", "=", "gallery"), ("approval_status", "=", "approved")])
    return sorted(rows, key=lambda m: (not m["is_cover"], m["display_order"] or 0, int(m["id"])))


def locate(store: Store, media_id: str, variant: str, expires: int | None, signature: str | None, staff) -> tuple[str, bool]:
    """Storage key of an image the caller may see, and whether it is public.

    `staff` returns the signed-in staff member or None; it is only asked for images that are not public.
    """
    media = store.get("EventMedia", media_id)
    if media is None or not media[f"{variant}_key"]:
        raise _not_found()
    key = media[f"{variant}_key"]
    event = store.get("Events", media["event_id"])
    if media["approval_status"] == "approved" and is_public(event, departments(store, True)):
        return key, True
    if expires and signature and preview_allowed(media, expires, signature):
        return key, False
    actor = staff()
    if actor is None or event is None or not can_on_event(actor, store, event, "view"):
        raise _not_found()
    return key, False
