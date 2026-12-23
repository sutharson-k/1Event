from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field as PField, StringConstraints, model_validator
from pydantic.alias_generators import to_camel

CHOICES = {"dropdown", "radio", "checkbox"}
TEXTS = {"short_text", "long_text"}
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Option = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class FormField(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    key: Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,39}$")]
    type: Literal["short_text", "long_text", "number", "dropdown", "radio", "checkbox", "date", "consent"]
    label: Text
    help: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    required: bool = False
    options: Annotated[list[Option], PField(max_length=50)] | None = None
    min: Annotated[float, PField(allow_inf_nan=False)] | None = None
    max: Annotated[float, PField(allow_inf_nan=False)] | None = None
    max_length: Annotated[int, PField(ge=1, le=5000)] | None = None

    @model_validator(mode="after")
    def consistent(self):
        # Settings that mean nothing for the type are dropped, so an editor can leave them behind.
        if self.type not in CHOICES or not self.options:
            self.options = None
        if self.type != "number":
            self.min = self.max = None
        if self.type not in TEXTS:
            self.max_length = None
        if self.type in ("dropdown", "radio") and not self.options:
            raise ValueError("Add at least one option.")
        if self.options and len(set(self.options)) != len(self.options):
            raise ValueError("Options must be different from each other.")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("The minimum is larger than the maximum.")
        return self


class FormDraft(BaseModel):
    fields: Annotated[list[FormField], PField(max_length=50)]

    @model_validator(mode="after")
    def unique_keys(self):
        keys = [f.key for f in self.fields]
        if len(set(keys)) != len(keys):
            raise ValueError("Every field needs its own key.")
        return self
