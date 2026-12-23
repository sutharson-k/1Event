from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.permissions.policy import Actor, current_staff, require_super
from app.repositories.store import Store, get_store
from app.routers.public import Page, PageSize
from app.schemas.events import RowId
from app.schemas.org import DepartmentCreate, DepartmentPatch, SettingsIn, StaffCreate, StaffPatch
from app.schemas.slideshow import SlideshowIn
from app.services import org, slideshow
from app.services.events import page_of
from app.services.org import Inviter, get_inviter

router = APIRouter(prefix="/admin")


@router.get("/me")
def me(actor: Actor = Depends(current_staff)):
    who = actor.identity
    ids = set() if actor.is_super else actor.departments(actor.role)
    return {"email": who.email, "name": f"{who.first_name} {who.last_name}".strip() or who.email,
            "role": actor.role, "departmentIds": [str(i) for i in sorted(ids)]}


@router.get("/slideshows/{name}")
def get_slideshow(name: Literal["hero", "past"], actor: Actor = Depends(require_super), store: Store = Depends(get_store)):
    return slideshow.configuration(store, name)


@router.put("/slideshows/{name}")
def put_slideshow(name: Literal["hero", "past"], body: SlideshowIn, actor: Actor = Depends(require_super), store: Store = Depends(get_store)):
    slideshow.configure(store, actor, name, body)
    return slideshow.configuration(store, name)


@router.get("/staff")
def list_staff(
    role: Literal["super_admin", "department_admin", "coordinator"] | None = None,
    department_id: Annotated[RowId | None, Query(alias="departmentId")] = None,
    page: Page = 1, page_size: PageSize = 20, actor: Actor = Depends(current_staff), store: Store = Depends(get_store),
):
    rows = [r for r in org.staff(store, actor) if (role is None or r["role_name"] == role)
            and (department_id is None or r["department_id"] == int(department_id))]
    rows, total = page_of(rows, page, page_size)
    return {"items": org.staff_json(store, rows), "total": total}


@router.post("/staff", status_code=201)
def add_staff(
    body: StaffCreate, actor: Actor = Depends(current_staff), store: Store = Depends(get_store), inviter: Inviter = Depends(get_inviter),
):
    return org.staff_json(store, [org.add_staff(store, inviter, actor, body)])[0]


@router.patch("/staff/{assignment_id}")
def update_staff(assignment_id: RowId, body: StaffPatch, actor: Actor = Depends(current_staff), store: Store = Depends(get_store)):
    return org.staff_json(store, [org.set_staff_active(store, actor, assignment_id, body.active)])[0]


@router.get("/departments")
def list_departments(actor: Actor = Depends(require_super), store: Store = Depends(get_store)):
    """Unlike the public list, this includes inactive departments."""
    items = [org.admin_department_json(r) for r in store.find("Departments", order="display_order")]
    return {"items": items, "total": len(items)}


@router.post("/departments", status_code=201)
def create_department(body: DepartmentCreate, actor: Actor = Depends(require_super), store: Store = Depends(get_store)):
    return org.admin_department_json(org.save_department(store, actor, body))


@router.patch("/departments/{department_id}")
def update_department(department_id: RowId, body: DepartmentPatch, actor: Actor = Depends(require_super), store: Store = Depends(get_store)):
    return org.admin_department_json(org.save_department(store, actor, body, department_id))


@router.get("/settings")
def get_settings(actor: Actor = Depends(require_super), store: Store = Depends(get_store)):
    items = org.all_settings(store)
    return {"items": items, "total": len(items)}


@router.put("/settings")
def put_settings(body: SettingsIn, actor: Actor = Depends(require_super), store: Store = Depends(get_store)):
    org.save_settings(store, actor, body)
    return get_settings(actor, store)


@router.get("/audit")
def get_audit(page: Page = 1, page_size: PageSize = 50, actor: Actor = Depends(require_super), store: Store = Depends(get_store)):
    items, total = org.audit_page(store, page, page_size)
    return {"items": items, "total": total}
