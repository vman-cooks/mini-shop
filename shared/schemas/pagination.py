"""Cursor-based pagination — stable for growing, high-write datasets.
 
Cursor pagination is used instead of LIMIT/OFFSET: offsets are unstable when
new rows arrive between pages and get pathologically slow deep into a table.
"""
 
from __future__ import annotations
 
import base64
import json
from typing import Generic, TypeVar
 
from pydantic import BaseModel, Field
 
T = TypeVar("T")
 
 
def encode_cursor(value: str) -> str:
    """Encode a cursor position as a URL-safe, opaque token."""
 
    raw = json.dumps({"k": value}, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")
 
 
def decode_cursor(token: str) -> str:
    """Decode a cursor token back to the key value.
 
    Raises:
        ValueError: if the token is malformed.
    """
 
    try:
        padding = "=" * (-len(token) % 4)
        raw = base64.urlsafe_b64decode(token + padding)
        payload = json.loads(raw)
        return str(payload["k"])
    except Exception as exc:  # noqa: BLE001 — any malformed input is a client error
        raise ValueError("invalid cursor token") from exc
 
 
class PageParams(BaseModel):
    """Query parameters shared by every paginated endpoint."""
 
    limit: int = Field(default=50, ge=1, le=200)
    cursor: str | None = None
 
 
class Page(BaseModel, Generic[T]):
    """One page of results plus the cursor for the next page."""
 
    items: list[T]
    next_cursor: str | None = None
    limit: int
 

def build_page(items: list[T], last_key: str | None, limit: int) -> Page[T]:
    """Construct a Page from fetched items.

    `last_key` should be the sort key of the final item, or None when the
    page was short (i.e. there is no next page).
    """

    next_cursor = encode_cursor(last_key) if len(items) == limit and last_key else None
    return Page(items=items, next_cursor=next_cursor, limit=limit)









