"""Chat request models."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: Annotated[str, StringConstraints(max_length=4000)]


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Question
    history: Annotated[list[ChatTurn], Field(max_length=6)] = []
    days: Annotated[int, Field(ge=1, le=365)] | None = None
    category: Annotated[str, StringConstraints(max_length=80)] | None = None
