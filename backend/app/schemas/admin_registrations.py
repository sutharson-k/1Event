from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.schemas.student import CamelModel


class Mark(CamelModel):
    registration_code: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9-]{1,40}$")]
    status: Literal["present", "absent"]


class AttendanceInput(CamelModel):
    marks: Annotated[list[Mark], Field(min_length=1, max_length=200)]
