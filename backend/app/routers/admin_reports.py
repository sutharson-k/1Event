from typing import Annotated

from fastapi import APIRouter, Query

from app.routers.admin_registrations import Staff
from app.routers.student import Data
from app.services import reports

router = APIRouter()


@router.get("/admin/reports/summary")
def summary(actor: Staff, store: Data, department_id: Annotated[str | None, Query(alias="departmentId", pattern=r"^[0-9]{1,18}$")] = None):
    return reports.summary(store, actor, department_id)
