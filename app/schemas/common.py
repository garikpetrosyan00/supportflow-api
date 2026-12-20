from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class Message(BaseModel):
    message: str


class Page(BaseModel, Generic[T]):  # noqa: UP046 - Pydantic generic syntax supports Python 3.10+
    items: list[T]
    total: int
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
