"""Shared FastAPI dependencies."""

import hmac
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.services.resort import ResortRunner, get_resort_runner

SessionDep = Annotated[AsyncSession, Depends(get_session)]
ResortDep = Annotated[ResortRunner, Depends(get_resort_runner)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

_bearer = HTTPBearer(auto_error=False)


async def require_token(
    settings: SettingsDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> None:
    """Settings refuse to load in production without a token, so None means development."""
    if settings.api_token is None:
        return
    given = credentials.credentials if credentials else ""
    expected = settings.api_token.get_secret_value()
    if not hmac.compare_digest(given.encode(), expected.encode()):
        raise HTTPException(401, "Missing or wrong API token", {"WWW-Authenticate": "Bearer"})
