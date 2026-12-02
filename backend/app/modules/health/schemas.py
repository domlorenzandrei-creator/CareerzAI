from typing import Literal

from pydantic import BaseModel


class HealthRead(BaseModel):
    status: Literal["ok"]
    app: str
    version: str
    environment: str


class DatabaseHealthRead(BaseModel):
    status: Literal["ok", "unavailable"]
    database: Literal["ok", "unavailable"]
    pgvector: str | None  # installed extension version, or null if not enabled in this DB
