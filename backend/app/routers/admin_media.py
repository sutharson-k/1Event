from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from app.permissions.policy import Actor, current_staff, load_event
from app.repositories.storage import Storage, get_storage
from app.repositories.store import Store, get_store
from app.routers.public import Page, PageSize
from app.schemas.events import RowId
from app.schemas.media import MediaOrder, MediaPatch
from app.services import media
from app.services.events import page_of

router = APIRouter(prefix="/admin")


@router.post("/events/{event_id}/media", status_code=201)
def upload_media(
    event_id: RowId, kind: Annotated[Literal["poster", "gallery"], Form()], file: Annotated[UploadFile, File()],
    actor: Actor = Depends(current_staff), store: Store = Depends(get_store), storage: Storage = Depends(get_storage),
):
    event = load_event(actor, store, event_id, "upload")
    data = file.file.read(media.MAX_BYTES + 1)
    return media.staff_json(media.upload(store, storage, actor, event, kind, data))


@router.put("/events/{event_id}/media/order")
def order_media(event_id: RowId, body: MediaOrder, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    event = load_event(actor, store, event_id, "approve_media")
    media.reorder(store, actor, event, body.ids)
    rows = [m for m in media.listing(store, actor, event_id, None) if m["kind"] == "gallery"]
    return {"items": [media.staff_json(m) for m in rows], "total": len(rows)}


@router.get("/media")
def list_media(
    event_id: Annotated[RowId | None, Query(alias="eventId")] = None,
    status: Literal["pending", "approved", "rejected", "unpublished"] | None = None,
    page: Page = 1, page_size: PageSize = 20, actor: Actor = Depends(current_staff), store: Store = Depends(get_store),
):
    rows, total = page_of(media.listing(store, actor, event_id, status), page, page_size)
    return {"items": [media.staff_json(m) for m in rows], "total": total}


@router.patch("/media/{media_id}")
def update_media(media_id: RowId, body: MediaPatch, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    item, event = media.load(actor, store, media_id, "upload")
    return media.staff_json(media.update(store, actor, event, item, body))


@router.delete("/media/{media_id}", status_code=204)
def delete_media(
    media_id: RowId, actor: Actor = Depends(current_staff), store: Store = Depends(get_store), storage: Storage = Depends(get_storage),
):
    item, event = media.load(actor, store, media_id, "upload")
    media.delete(store, storage, actor, event, item)


@router.post("/media/{media_id}/{decision}")
def review_media(
    media_id: RowId, decision: Literal["approve", "reject", "unpublish"],
    actor: Actor = Depends(current_staff), store: Store = Depends(get_store),
):
    item, event = media.load(actor, store, media_id, "approve_media")
    result = {"approve": "approved", "reject": "rejected", "unpublish": "unpublished"}[decision]
    return media.staff_json(media.review(store, actor, event, item, result))
