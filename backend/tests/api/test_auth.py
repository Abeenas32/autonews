import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings, get_settings
from app.main import app


async def test_token(api: httpx.AsyncClient, settings: Settings) -> None:
    locked = settings.model_copy(update={"api_token": SecretStr("right")})
    app.dependency_overrides[get_settings] = lambda: locked
    for path in ("/stories", "/articles", "/categories", "/sources", "/watchlist"):
        assert (await api.get(path)).status_code == 401
        wrong = await api.get(path, headers={"Authorization": "Bearer wrong"})
        assert wrong.status_code == 401
        right = await api.get(path, headers={"Authorization": "Bearer right"})
        assert right.status_code == 200
    assert (await api.get("/health")).status_code == 200


def test_production_needs_a_token() -> None:
    with pytest.raises(ValidationError, match="API_TOKEN"):
        Settings(_env_file=None, environment="production", api_token=None)
