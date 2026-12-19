"""Article response models."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.categories import CategoryBrief


class SourceBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class ArticleOut(BaseModel):
    """A summarized article, as shown on a news card."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    headline: str
    intro: str
    tags: list[str]
    published_at: datetime
    source: SourceBrief
    categories: list[CategoryBrief]


class ArticlePage(BaseModel):
    items: list[ArticleOut]
    total: int
