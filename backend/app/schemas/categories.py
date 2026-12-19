"""Category request and response models."""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Keyword = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Keywords = Annotated[list[Keyword], Field(max_length=50)]
Icon = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]


class CategoryBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    icon: str | None
    color: str | None


class CategoryOut(CategoryBrief):
    description: str
    keywords: list[str]
    sort_order: int
    enabled: bool
    is_fallback: bool


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    description: Description = ""
    keywords: Keywords = []
    icon: Icon | None = None
    color: Color | None = None


class CategoryUpdate(BaseModel):
    """Omitted fields stay unchanged. Only icon and color can be cleared with null."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    description: Description | None = None
    keywords: Keywords | None = None
    icon: Icon | None = None
    color: Color | None = None
    enabled: bool | None = None

    @model_validator(mode="after")
    def _no_null_for_required(self) -> Self:
        for field in ("name", "description", "keywords", "enabled"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class CategoryOrder(BaseModel):
    ids: list[int]


class ResortStatus(BaseModel):
    running: bool
    last_updated: int | None = None
    last_failed: int | None = None
