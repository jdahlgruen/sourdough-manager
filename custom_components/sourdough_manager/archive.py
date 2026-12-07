"""Persistent feed archive that outlives config entries."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


def add_record(records: list[dict], record: dict) -> list[dict]:
    """Add a record; a record with the same id replaces the old one."""
    if any(item.get("id") == record["id"] for item in records):
        return [record if item.get("id") == record["id"] else item for item in records]
    return [*records, record]


def update_record(records: list[dict], feed_id: str, **changes: Any) -> list[dict]:
    """Change fields of one record; unknown id raises ValueError."""
    if not any(item.get("id") == feed_id for item in records):
        raise ValueError(f"Unknown feed id: {feed_id}")
    return [
        {**item, **changes} if item.get("id") == feed_id else item
        for item in records
    ]


def delete_record(records: list[dict], feed_id: str) -> list[dict]:
    """Remove a record; unknown id leaves the content unchanged."""
    return [item for item in records if item.get("id") != feed_id]


def import_history(
    records: list[dict], entry_id: str, starter: str, history: list[dict]
) -> list[dict]:
    """Import a starter's feed history once (only if entry has no records)."""
    if any(item.get("entry_id") == entry_id for item in records):
        return list(records)
    imported = [
        {
            "id": feed.get("id"),
            "entry_id": entry_id,
            "starter": starter,
            "fed_at": feed.get("fed_at"),
            "location": feed.get("location"),
            "flour": None,
            "ratio": None,
            "note": None,
        }
        for feed in history
    ]
    return [*records, *imported]


def sorted_newest_first(records: list[dict]) -> list[dict]:
    """Return records sorted by fed_at, newest first."""
    return sorted(records, key=lambda item: item.get("fed_at") or "", reverse=True)


def latest_for(records: list[dict], entry_id: str) -> dict | None:
    """Return the newest record of one entry, or None."""
    own = [item for item in records if item.get("entry_id") == entry_id]
    return sorted_newest_first(own)[0] if own else None


class ArchiveStore:
    """One shared archive store per hass; data shape {"feeds": [...]}."""

    def __init__(self, hass: HomeAssistant) -> None:
        # Imported lazily so the pure functions load without the package.
        from homeassistant.helpers.storage import Store

        from .const import ARCHIVE_STORAGE_KEY, ARCHIVE_STORAGE_VERSION

        self._store: Store[dict[str, Any]] = Store(
            hass, ARCHIVE_STORAGE_VERSION, ARCHIVE_STORAGE_KEY
        )
        self._lock = asyncio.Lock()

    async def async_load(self) -> list[dict]:
        data = await self._store.async_load()
        return list((data or {}).get("feeds", []))

    async def async_save(self, records: list[dict]) -> None:
        await self._store.async_save({"feeds": records})

    async def async_update(
        self, fn: Callable[[list[dict]], list[dict]]
    ) -> list[dict]:
        """Load, apply fn and save under the writer lock; return new records."""
        async with self._lock:
            records = fn(await self.async_load())
            await self.async_save(records)
            return records
