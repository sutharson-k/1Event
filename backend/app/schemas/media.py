from typing import Annotated

from pydantic import Field

from app.schemas.events import CamelModel, RowId


class MediaPatch(CamelModel):
    caption: Annotated[str, Field(max_length=255)] | None = None
    alt_text: Annotated[str, Field(max_length=255)] | None = None
    is_cover: bool | None = None


class MediaOrder(CamelModel):
    ids: list[RowId] = Field(max_length=500)
