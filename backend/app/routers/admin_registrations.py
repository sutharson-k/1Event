from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.permissions.policy import Actor, current_staff, load_event
from app.routers.student import Data, Id, Page, PageSize
from app.schemas.admin_registrations import AttendanceInput
from app.schemas.forms import FormDraft
from app.services import attendance, audit, forms, notifications

router = APIRouter()
Staff = Annotated[Actor, Depends(current_staff)]


@router.get("/admin/events/{event_id}/form")
def get_form(event_id: Id, actor: Staff, store: Data):
    return forms.draft_view(store, load_event(actor, store, event_id, "view"))


@router.put("/admin/events/{event_id}/form")
def put_form(event_id: Id, body: FormDraft, actor: Staff, store: Data):
    return forms.save_draft(store, load_event(actor, store, event_id, "edit"), body)


@router.post("/admin/events/{event_id}/form/publish")
def publish_form(event_id: Id, actor: Staff, store: Data):
    event = load_event(actor, store, event_id, "edit")
    result = forms.publish(store, event, actor.user_id)
    audit.record(store, actor, "form.publish", "event", event_id, event["department_id"], {"version": result["versionNumber"]})
    return result


@router.get("/admin/events/{event_id}/registrations")
def list_registrations(event_id: Id, actor: Staff, store: Data, page: Page = 1, page_size: PageSize = 20,
                       status: Literal["confirmed", "cancelled"] | None = None):
    return attendance.list_registrations(store, load_event(actor, store, event_id, "registrations"), status, page, page_size)


@router.get("/admin/events/{event_id}/registrations.csv")
def export_registrations(event_id: Id, actor: Staff, store: Data):
    chunks = attendance.export_csv(store, actor, load_event(actor, store, event_id, "registrations"))
    return StreamingResponse(chunks, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="registrations-{event_id}.csv"', "Cache-Control": "no-store"})


@router.put("/admin/events/{event_id}/attendance")
def mark_attendance(event_id: Id, body: AttendanceInput, actor: Staff, store: Data):
    return attendance.mark(store, actor, load_event(actor, store, event_id, "attendance"), body.marks)


@router.get("/admin/notifications")
def staff_notifications(actor: Staff, store: Data, page: Page = 1, page_size: PageSize = 20):
    return notifications.list_for(store, actor.user_id, page, page_size)
