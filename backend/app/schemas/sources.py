"""Source request and response models."""

from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: str
    url: str
    weight: float
    default_category_id: int | None
    enabled: bool


class SourceUpdate(BaseModel):
    """Omitted fields stay unchanged; null clears the category hint."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    default_category_id: int | None = None

    @model_validator(mode="after")
    def _enabled_not_null(self) -> Self:
        if "enabled" in self.model_fields_set and self.enabled is None:
            raise ValueError("enabled cannot be null")
        return self
