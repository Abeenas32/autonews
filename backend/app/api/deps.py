"""Shared FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.services.resort import ResortRunner, get_resort_runner

SessionDep = Annotated[AsyncSession, Depends(get_session)]
ResortDep = Annotated[ResortRunner, Depends(get_resort_runner)]
