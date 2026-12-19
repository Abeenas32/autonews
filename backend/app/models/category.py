"""User-defined categories."""

from sqlalchemy import ARRAY, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        Index("uq_categories_name_lower", func.lower(text("name")), unique=True),
        # At most one fallback ("Other") category.
        Index(
            "uq_categories_is_fallback",
            "is_fallback",
            unique=True,
            postgresql_where=text("is_fallback"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str] = mapped_column(Text, server_default="")
    keywords: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    icon: Mapped[str | None] = mapped_column(String(40))
    color: Mapped[str | None] = mapped_column(String(20))
    sort_order: Mapped[int] = mapped_column(server_default="0")
    enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    is_fallback: Mapped[bool] = mapped_column(server_default=text("false"))
