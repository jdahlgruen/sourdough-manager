"""Persistent feed archive that outlives config entries."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

FEED_FIELDS = ("flour", "ratio", "note")
PREFILLED_FIELDS = ("flour", "ratio")


def utc_iso(value: Any) -> Any:
    """Normalise an aware ISO timestamp to UTC; other values stay unchanged."""
    if not isinstance(value, str):
        return value
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return value
    if parsed.tzinfo is None:
        return value
    return parsed.astimezone(UTC).isoformat()


def _fed_at_key(item: dict) -> tuple[float, str]:
    """Sort key by fed_at instant; unparsable or missing values sort oldest."""
    value = item.get("fed_at")
    raw = value if isinstance(value, str) else ""
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return float("-inf"), raw
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.timestamp(), raw


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def resolve_feed_fields(given: dict, next_values: dict) -> dict:
    """Given non-empty values win; missing or empty ones use the next_* values."""
    resolved = {}
    for field in FEED_FIELDS:
        value = given.get(field)
        if _blank(value):
            value = next_values.get(field)
        resolved[field] = None if _blank(value) else value
    return resolved


def prefill_next(next_values: dict, latest: dict | None) -> dict:
    """Fill empty flour/ratio from the newest feed; note is never prefilled."""
    result = dict(next_values)
    for field in PREFILLED_FIELDS:
        if _blank(result.get(field)) and latest and not _blank(latest.get(field)):
            result[field] = latest[field]
    return result


Ratio = tuple[float, float, float]


def parse_ratio(value: str | None) -> Ratio | None:
    """Read "starter:flour:water" (comma or dot decimals); anything else is None."""
    if not isinstance(value, str):
        return None
    parts = value.split(":")
    if len(parts) != 3:
        return None
    try:
        a, b, c = (float(part.strip().replace(",", ".")) for part in parts)
    except ValueError:
        return None
    return a, b, c


def format_ratio(parts: Ratio) -> str:
    """Write a ratio with one decimal, decimal comma and no trailing zeros."""
    return ":".join(f"{round(part, 1):g}".replace(".", ",") for part in parts)


def with_ratio_part(value: str | None, index: int, part: float) -> str:
    """Replace one part of a ratio; an unreadable ratio starts from 1:1:1."""
    parts = list(parse_ratio(value) or (1.0, 1.0, 1.0))
    parts[index] = part
    return format_ratio((parts[0], parts[1], parts[2]))


def feed_label_suffix(feed: dict) -> str:
    """" · flour · ratio" for the feed selector; missing parts are left out."""
    shown = [feed.get(field) for field in PREFILLED_FIELDS]
    return "".join(f" · {value}" for value in shown if not _blank(value))


def archive_record(entry_id: str, starter: str, feed: dict) -> dict:
    """Build an archive record from a starter feed-history record."""
    return {
        "id": feed.get("id"),
        "entry_id": entry_id,
        "starter": starter,
        "fed_at": utc_iso(feed.get("fed_at")),
        "location": feed.get("location"),
        "flour": feed.get("flour"),
        "ratio": feed.get("ratio"),
        "note": feed.get("note"),
    }


def add_record(records: list[dict], record: dict) -> list[dict]:
    """Add a record; a record with the same id replaces the old one."""
    if any(item.get("id") == record["id"] for item in records):
        return [record if item.get("id") == record["id"] else item for item in records]
    return [*records, record]


def update_record(records: list[dict], feed_id: str, **changes: Any) -> list[dict]:
    """Change fields of one record; unknown id raises ValueError."""
    if not any(item.get("id") == feed_id for item in records):
        raise ValueError(f"Unknown feed id: {feed_id}")
    if "fed_at" in changes:
        changes["fed_at"] = utc_iso(changes["fed_at"])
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
    imported = [archive_record(entry_id, starter, feed) for feed in history]
    return [*records, *imported]


def sorted_newest_first(records: list[dict]) -> list[dict]:
    """Return records sorted by fed_at, newest first."""
    return sorted(records, key=_fed_at_key, reverse=True)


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

        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(
            hass, ARCHIVE_STORAGE_VERSION, ARCHIVE_STORAGE_KEY
        )
        self._lock = asyncio.Lock()
        # Last loaded or saved records, for synchronous reads by entities.
        self.records: list[dict] = []

    async def async_load(self) -> list[dict]:
        data = await self._store.async_load()
        self.records = list((data or {}).get("feeds", []))
        return list(self.records)

    async def async_save(self, records: list[dict]) -> None:
        from homeassistant.helpers.dispatcher import async_dispatcher_send

        from .const import SIGNAL_ARCHIVE_UPDATED

        await self._store.async_save({"feeds": records})
        self.records = list(records)
        async_dispatcher_send(self._hass, SIGNAL_ARCHIVE_UPDATED)

    async def async_update(
        self, fn: Callable[[list[dict]], list[dict]]
    ) -> list[dict]:
        """Load, apply fn and save under the writer lock; return new records."""
        async with self._lock:
            records = fn(await self.async_load())
            await self.async_save(records)
            return records
