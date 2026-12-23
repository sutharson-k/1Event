from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

RowId = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,18}$")]
Millis = Annotated[int, Field(ge=0, le=4_102_444_800_000)]  # up to the year 2100
Category = Literal[
    "symposium", "workshop", "hackathon", "coding_competition", "cybersecurity_event", "seminar",
    "cultural_event", "sports", "industrial_visit", "guest_lecture", "placement_training", "other",
]
PublicationStatus = Literal["draft", "pending_approval", "published", "rejected", "archived"]
Link = Annotated[str, StringConstraints(pattern=r"^https?://[^\s\"'<>]+$", max_length=2000)]


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, str_strip_whitespace=True)


class Eligibility(CamelModel):
    department_ids: list[RowId] = Field(default=[], max_length=100)
    years: list[Annotated[int, Field(ge=1, le=6)]] = Field(default=[], max_length=6)


class EventPatch(CamelModel):
    """Every field is optional; the service checks the event that results."""
    title: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    description: Annotated[str, Field(max_length=10000)] | None = None
    department_id: RowId | None = None
    category: Category | None = None
    event_type: Annotated[str, Field(max_length=30)] | None = None
    starts_at: Millis | None = None
    ends_at: Millis | None = None
    venue: Annotated[str, Field(max_length=200)] | None = None
    meeting_link: Link | None = None
    reg_opens_at: Millis | None = None
    reg_closes_at: Millis | None = None
    capacity: Annotated[int, Field(ge=1, le=100_000)] | None = None
    eligibility: Eligibility | None = None
    participation: Literal["individual", "team"] | None = None
    team_min: Annotated[int, Field(ge=1, le=100)] | None = None
    team_max: Annotated[int, Field(ge=1, le=100)] | None = None
    contact: Annotated[str, Field(max_length=2000)] | None = None
    instructions: Annotated[str, Field(max_length=10000)] | None = None
    featured: bool | None = None
    certificate_enabled: bool | None = None
    cancel_until: Millis | None = None


class EventCreate(EventPatch):
    title: Annotated[str, Field(min_length=1, max_length=200)]
    department_id: RowId
    category: Category
    starts_at: Millis
    ends_at: Millis
    reg_opens_at: Millis
    reg_closes_at: Millis
    capacity: Annotated[int, Field(ge=1, le=100_000)]
    participation: Literal["individual", "team"] = "individual"
    featured: bool = False
    certificate_enabled: bool = False


class Rejection(CamelModel):
    review_note: Annotated[str, Field(min_length=1, max_length=2000)]


class CoordinatorList(CamelModel):
    user_ids: list[RowId] = Field(max_length=50)
