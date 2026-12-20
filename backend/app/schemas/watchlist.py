"""Watchlist request and response models."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

Kind = Literal["person", "team", "company", "topic"]
Term = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]


class WatchEntryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term: Term
    kind: Kind


class WatchEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    term: str
    kind: Kind
    created_at: datetime
