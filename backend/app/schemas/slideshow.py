from typing import Annotated

from pydantic import Field

from app.schemas.events import CamelModel, Millis, RowId


class SlideIn(CamelModel):
    event_id: RowId
    media_id: RowId | None = None
    caption: Annotated[str, Field(max_length=200)] | None = None
    focal_x: float = Field(default=0.5, ge=0, le=1)
    focal_y: float = Field(default=0.5, ge=0, le=1)
    visible_from: Millis | None = None
    visible_until: Millis | None = None


class SlideshowIn(CamelModel):
    autoplay: bool = True
    interval_ms: int = Field(default=5000, ge=3000, le=15000)
    items: list[SlideIn] = Field(default=[], max_length=30)
