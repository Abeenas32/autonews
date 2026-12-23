"""SQLAlchemy models. Import from here so every table is registered on Base."""

from app.models.article import Article, ArticleCategory
from app.models.base import Base
from app.models.category import Category
from app.models.chunk import ArticleChunk
from app.models.llm_call import LLMCall
from app.models.source import Source
from app.models.story import Feedback, Story
from app.models.thread import StoryThread
from app.models.watch import Alert, Digest, WatchEntry

__all__ = [
    "Alert",
    "Article",
    "ArticleCategory",
    "ArticleChunk",
    "Base",
    "Category",
    "Digest",
    "Feedback",
    "LLMCall",
    "Source",
    "Story",
    "StoryThread",
    "WatchEntry",
]
