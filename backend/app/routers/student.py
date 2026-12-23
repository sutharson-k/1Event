from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Path, Query, Response

from app.auth.identity import Identity, current_student
from app.repositories.storage import Storage, get_storage
from app.repositories.store import Store, get_store
from app.schemas.student import ProfileInput, RegistrationInput
from app.services import audit, forms, notifications, profiles, registration

router = APIRouter()
Id = Annotated[str, Path(pattern=r"^[0-9]{1,18}$")]
Page = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(alias="pageSize", ge=1, le=100)]
Student = Annotated[Identity, Depends(current_student)]
Data = Annotated[Store, Depends(get_store)]


@router.get("/me/profile")
def get_profile(student: Student, store: Data):
    return profiles.view(student, profiles.by_user(store, student.user_id))


@router.put("/me/profile")
def put_profile(body: ProfileInput, student: Student, store: Data):
    return profiles.view(student, profiles.save(store, student, body))


@router.get("/events/{event_id}/form")
def get_form(event_id: Id, student: Student, store: Data):
    return forms.public_view(store, registration.published_event(store, event_id))


@router.post("/events/{event_id}/registrations", status_code=201)
def register(event_id: Id, body: RegistrationInput, student: Student, store: Data,
             idempotency_key: Annotated[str, Header(pattern=r"^[A-Za-z0-9_-]{8,64}$")]):
    row = registration.register(store, student, event_id, idempotency_key, body.form_version_id, body.answers, body.team)
    return registration.views(store, [row], audit.now_ms())[0]


@router.get("/me/registrations")
def my_registrations(student: Student, store: Data, page: Page = 1, page_size: PageSize = 20,
                     tab: Literal["upcoming", "ongoing", "completed", "cancelled"] | None = None):
    return registration.list_mine(store, student.user_id, tab, page, page_size)


@router.post("/me/registrations/{registration_id}/cancel")
def cancel(registration_id: Id, student: Student, store: Data):
    return registration.views(store, [registration.cancel(store, student, registration_id)], audit.now_ms())[0]


@router.get("/me/registrations/{registration_id}/calendar.ics")
def calendar(registration_id: Id, student: Student, store: Data):
    return Response(registration.calendar(store, student, registration_id), media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="event.ics"', "Cache-Control": "no-store"})


@router.get("/me/notifications")
def my_notifications(student: Student, store: Data, page: Page = 1, page_size: PageSize = 20):
    return notifications.list_for(store, student.user_id, page, page_size)


@router.post("/me/notifications/{notification_id}/read")
def read_notification(notification_id: Id, student: Student, store: Data):
    return notifications.mark_read(store, student.user_id, notification_id)


@router.get("/me/certificates")
def my_certificates(student: Student, store: Data, page: Page = 1, page_size: PageSize = 20):
    return registration.list_certificates(store, student.user_id, page, page_size)


@router.get("/me/certificates/{certificate_id}/file")
def my_certificate_file(certificate_id: Id, student: Student, store: Data, response: Response,
                        storage: Annotated[Storage, Depends(get_storage)]):
    response.headers["Cache-Control"] = "no-store"
    return {"url": storage.signed_url(registration.certificate_key(store, student.user_id, certificate_id), 120)}
