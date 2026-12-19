"""News sources."""

from sqlalchemy import ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.category import Category


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    type: Mapped[str] = mapped_column(String(20), server_default="rss")
    url: Mapped[str] = mapped_column(Text, unique=True)
    weight: Mapped[float] = mapped_column(server_default="1")
    default_category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL")
    )
    enabled: Mapped[bool] = mapped_column(server_default=text("true"))

    default_category: Mapped[Category | None] = relationship()
