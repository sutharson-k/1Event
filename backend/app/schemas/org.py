from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.schemas.events import CamelModel, RowId

# Only characters the store accepts in filters.
Email = Annotated[str, StringConstraints(
    to_lower=True, max_length=254, pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]*@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")]


class StaffCreate(CamelModel):
    email: Email
    first_name: Annotated[str, Field(min_length=1, max_length=75)]
    last_name: Annotated[str, Field(max_length=75)] = ""
    role: Literal["super_admin", "department_admin", "coordinator"]
    department_id: RowId | None = None


class StaffPatch(CamelModel):
    active: bool


class DepartmentCreate(CamelModel):
    code: Annotated[str, StringConstraints(to_upper=True, min_length=1, max_length=50)]
    name: Annotated[str, Field(min_length=1, max_length=120)]
    description: Annotated[str, Field(max_length=10000)] | None = None
    display_order: Annotated[int, Field(ge=0, le=10000)] | None = None


class DepartmentPatch(CamelModel):
    code: Annotated[str, StringConstraints(to_upper=True, min_length=1, max_length=50)] | None = None
    name: Annotated[str, Field(min_length=1, max_length=120)] | None = None
    description: Annotated[str, Field(max_length=10000)] | None = None
    display_order: Annotated[int, Field(ge=0, le=10000)] | None = None
    active: bool | None = None


class Setting(CamelModel):
    key: Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_.-]{0,79}$")]
    value: Annotated[str, Field(max_length=10000)] | None = None
    is_public: bool = False


class SettingsIn(CamelModel):
    items: list[Setting] = Field(max_length=100)
