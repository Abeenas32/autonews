from app.core.db import normalize_database_url


def test_supabase_url_is_adapted_to_asyncpg() -> None:
    url = normalize_database_url("postgresql://u:p@host:5432/db?sslmode=require")
    assert url.drivername == "postgresql+asyncpg"
    assert dict(url.query) == {"ssl": "require"}
