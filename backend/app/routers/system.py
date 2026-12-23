from fastapi import APIRouter, Depends, Request

from app.auth.identity import Identity, current_student
from app.config.settings import get_settings
from app.errors import ApiError

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok", "environment": get_settings().env}


@router.get("/diagnostics/headers", include_in_schema=False)
def header_names(request: Request):
    """Names only, never values. Off unless DIAGNOSTICS=1 outside production."""
    if not get_settings().diagnostics:
        raise ApiError(404, "not_found", "Not found.")
    return {"names": sorted(n for n in request.headers.keys() if n.startswith("x-zc"))}


@router.get("/me")
def me(student: Identity = Depends(current_student)):
    return {"email": student.email, "firstName": student.first_name, "lastName": student.last_name}
