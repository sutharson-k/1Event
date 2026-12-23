from typing import Annotated, Callable, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse

from app.auth.identity import current_identity
from app.catalyst.gateway import CatalystGateway, get_gateway
from app.errors import ApiError
from app.permissions.policy import Actor, current_staff
from app.repositories.cache import PublicCache, get_cache
from app.repositories.storage import Storage, get_storage
from app.repositories.store import Store, get_store
from app.schemas.events import Category, RowId
from app.services import events, media, org, slideshow

router = APIRouter()
Page = Annotated[int, Query(ge=1, le=100_000)]
PageSize = Annotated[int, Query(alias="pageSize", ge=1, le=100)]


def get_staff_lookup(gateway: CatalystGateway = Depends(get_gateway), store: Store = Depends(get_store)) -> Callable[[], Actor | None]:
    """Resolve the caller only when an image isn't public, so public images skip the identity call."""
    def lookup():
        try:
            return current_staff(current_identity(gateway), store)
        except ApiError as err:
            if err.status in (401, 403):
                return None
            raise
    return lookup


@router.get("/departments")
def list_departments(page: Page = 1, page_size: PageSize = 100, store: Store = Depends(get_store)):
    rows, total = events.page_of(list(events.departments(store, True).values()), page, page_size)
    return {"items": [events.department_json(d) for d in rows], "total": total}


@router.get("/departments/{department_id}")
def get_department(department_id: RowId, store: Store = Depends(get_store)):
    row = store.get("Departments", department_id)
    if row is None or not row["active"]:
        raise ApiError(404, "department_not_found", "This department could not be found.")
    return events.department_json(row)


@router.get("/events")
def list_events(
    timing: Literal["upcoming", "completed"] | None = None,
    department_id: Annotated[RowId | None, Query(alias="departmentId")] = None,
    category: Category | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort: Literal["startsAt", "-startsAt"] | None = None,
    page: Page = 1, page_size: PageSize = 20, store: Store = Depends(get_store),
):
    rows, total = events.page_of(events.public_list(store, timing, department_id, category, q, sort), page, page_size)
    return {"items": events.cards(store, rows), "total": total}


@router.get("/events/{event_id}")
def get_event(event_id: RowId, store: Store = Depends(get_store)):
    return events.details(store, [events.public_event(store, event_id)])[0]


@router.get("/events/{event_id}/gallery")
def get_gallery(event_id: RowId, page: Page = 1, page_size: PageSize = 100, store: Store = Depends(get_store)):
    rows, total = events.page_of(media.gallery(store, events.public_event(store, event_id)), page, page_size)
    return {"items": [events.media_json(m) for m in rows], "total": total}


@router.get("/home")
def home(store: Store = Depends(get_store), cache: PublicCache = Depends(get_cache)):
    # Changes can take up to 30 seconds to show. Images check their own approval on every request.
    return cache.get_or_make("home", 30, lambda: slideshow.home(store))


@router.get("/site")
def site(store: Store = Depends(get_store), cache: PublicCache = Depends(get_cache)):
    return cache.get_or_make("site", 60, lambda: org.public_settings(store))


@router.get("/media/{media_id}/{variant}", response_class=RedirectResponse)
def get_media(
    media_id: RowId, variant: Literal["thumb", "display"], expires: int | None = None, signature: str | None = None,
    store: Store = Depends(get_store), storage: Storage = Depends(get_storage), staff=Depends(get_staff_lookup),
):
    key, public = media.locate(store, media_id, variant, expires, signature, staff)
    cache = "public, max-age=60" if public else "private, no-store"
    return RedirectResponse(storage.signed_url(key, 300), 302, headers={"Cache-Control": cache})
