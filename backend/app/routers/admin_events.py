from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.permissions.policy import Actor, current_staff, load_event
from app.repositories.store import Row, Store, get_store
from app.routers.public import Page, PageSize
from app.schemas.events import CoordinatorList, EventCreate, EventPatch, PublicationStatus, Rejection, RowId
from app.services import events

router = APIRouter(prefix="/admin/events")


def _view(store: Store, actor: Actor, event: Row) -> dict:
    return events.staff_events(store, actor, [event])[0]


@router.get("")
def list_events(
    status: PublicationStatus | None = None, timing: Literal["upcoming", "completed"] | None = None,
    department_id: Annotated[RowId | None, Query(alias="departmentId")] = None,
    q: Annotated[str | None, Query(max_length=100)] = None, sort: Literal["startsAt", "-startsAt"] | None = None,
    page: Page = 1, page_size: PageSize = 20, actor: Actor = Depends(current_staff), store: Store = Depends(get_store),
):
    where = events.by_timing(timing)
    if status:
        where.append(("publication_status", "=", status))
    rows = [e for e in events.visible_events(store, actor, where)
            if events.matches(e, q) and (department_id is None or e["department_id"] == int(department_id))]
    rows.sort(key=lambda e: e["starts_at"], reverse=events.sort_column(sort, timing).startswith("-"))
    rows, total = events.page_of(rows, page, page_size)
    return {"items": events.staff_events(store, actor, rows), "total": total}


@router.post("", status_code=201)
def create_event(body: EventCreate, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    return _view(store, actor, events.create(store, actor, body))


@router.get("/{event_id}")
def get_event(event_id: RowId, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    return _view(store, actor, load_event(actor, store, event_id, "view"))


@router.patch("/{event_id}")
def update_event(event_id: RowId, body: EventPatch, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    return _view(store, actor, events.update(store, actor, load_event(actor, store, event_id, "edit"), body))


@router.post("/{event_id}/submit")
def submit_event(event_id: RowId, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    return _view(store, actor, events.submit(store, actor, load_event(actor, store, event_id, "submit")))


@router.post("/{event_id}/reject")
def reject_event(event_id: RowId, body: Rejection, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    return _view(store, actor, events.reject(store, actor, load_event(actor, store, event_id, "publish"), body.review_note))


@router.post("/{event_id}/publish")
def publish_event(event_id: RowId, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    return _view(store, actor, events.publish(store, actor, load_event(actor, store, event_id, "publish")))


@router.post("/{event_id}/cancel")
def cancel_event(event_id: RowId, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    return _view(store, actor, events.cancel(store, actor, load_event(actor, store, event_id, "publish")))


@router.post("/{event_id}/archive")
def archive_event(event_id: RowId, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    return _view(store, actor, events.archive(store, actor, load_event(actor, store, event_id, "publish")))


@router.put("/{event_id}/coordinators")
def set_coordinators(event_id: RowId, body: CoordinatorList, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    event = load_event(actor, store, event_id, "assign")
    events.set_coordinators(store, actor, event, body.user_ids)
    return _view(store, actor, event)
