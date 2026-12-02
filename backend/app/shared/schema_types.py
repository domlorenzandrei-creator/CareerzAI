"""Reusable Pydantic field types and validators shared by request schemas.

Constraints sit on the inner `str`/`int` so an explicit null skips them instead of crashing
(`Field(max_length=...)` on `str | None` raises a TypeError on None, which would be a 500).
"""

from decimal import Decimal
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator, Field, HttpUrl, TypeAdapter


def strip_to_none(value: Any) -> Any:
    """Trim strings; treat empty/whitespace-only as 'not provided' (None)."""
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def strip(value: Any) -> Any:
    return value.strip() if isinstance(value, str) else value


def _upper_strip(value: Any) -> Any:
    value = strip_to_none(value)
    return value.upper() if isinstance(value, str) else value


_HTTP_URL = TypeAdapter(HttpUrl)


def _https_url(value: str) -> str:
    """Validate as a URL, require https, and keep it as a plain normalised string."""
    url = _HTTP_URL.validate_python(value)
    if url.scheme != "https":
        raise ValueError("URL must use https")
    return str(url)


ShortText = Annotated[Annotated[str, Field(max_length=200)] | None, BeforeValidator(strip_to_none)]
LongText = Annotated[Annotated[str, Field(max_length=5000)] | None, BeforeValidator(strip_to_none)]
RequiredName = Annotated[str, BeforeValidator(strip), Field(min_length=1, max_length=200)]
Years = Annotated[Decimal, Field(ge=0, le=60, max_digits=3, decimal_places=1)]
Currency = Annotated[
    Annotated[str, Field(pattern=r"^[A-Z]{3}$")] | None,
    BeforeValidator(_upper_strip),
    Field(description="ISO 4217 code, e.g. USD, PHP, EUR"),
]
SalaryAmount = Annotated[int, Field(ge=0, le=1_000_000_000)] | None
Proficiency = Annotated[
    int,
    Field(ge=1, le=5, description="1 beginner, 2 elementary, 3 intermediate, 4 advanced, 5 expert"),
]
HttpsUrl = Annotated[
    str,
    Field(max_length=500, json_schema_extra={"format": "uri"}),
    AfterValidator(_https_url),
]
