from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

RowId = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,18}$")]


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ProfileInput(CamelModel):
    """There is no email here on purpose: it comes from the signed-in identity."""
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150, pattern=r"^[^\x00-\x1f\x7f<>]+$")]
    register_number: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9/-]{3,39}$")]
    department_id: RowId
    study_year: Annotated[int, Field(ge=1, le=5)]
    section: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9 -]{1,10}$")]
    mobile: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^(\+?[0-9][0-9 -]{6,18})?$")] | None = None


class TeamInput(CamelModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80, pattern=r"^[^\x00-\x1f\x7f<>]+$")]
    member_emails: Annotated[list[Annotated[str, StringConstraints(max_length=254)]], Field(max_length=50)] = []


class RegistrationInput(CamelModel):
    form_version_id: RowId | None = None
    answers: dict[str, Any] = {}
    team: TeamInput | None = None
