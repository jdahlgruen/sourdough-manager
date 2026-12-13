"""Fork: flour, ratio and note per feed, wired to the persistent archive.

Kept out of coordinator.py so upstream merges stay small; the coordinator
inherits FeedArchiveMixin and calls it from its feed mutations.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Literal

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .archive import (
    FEED_FIELDS,
    ArchiveStore,
    add_record,
    archive_record,
    delete_record,
    import_history,
    latest_for,
    prefill_next,
    resolve_feed_fields,
    update_record,
)
from .const import DOMAIN
from .models import parse_datetime

FeedField = Literal["flour", "ratio", "note"]
NEXT_KEYS: dict[str, str] = {field: f"next_{field}" for field in FEED_FIELDS}
EDIT_KEYS: dict[str, str] = {field: f"edit_{field}" for field in FEED_FIELDS}

_LOGGER = logging.getLogger(__name__)


def _clean(value: str) -> str | None:
    return value.strip() or None


def _minute(value: str | None) -> datetime | None:
    """Feed time to the minute: the date and time entities drop seconds."""
    parsed = parse_datetime(value)
    return parsed.replace(second=0, microsecond=0) if parsed else None


class FeedArchiveMixin:
    """Archive and next-feed-field behaviour for SourdoughCoordinator."""

    data: dict[str, Any]

    @property
    def archive(self) -> ArchiveStore:
        return self.hass.data[DOMAIN]["archive"]

    def next_values(self) -> dict[str, str | None]:
        """Current values of the flour, ratio and note text entities."""
        return {field: self.data.get(key) for field, key in NEXT_KEYS.items()}

    def feed_fields(
        self, flour: str | None, ratio: str | None, note: str | None
    ) -> dict[str, str | None]:
        """Resolve one feed's fields; empty or missing values use next_*."""
        return resolve_feed_fields(
            {"flour": flour, "ratio": ratio, "note": note}, self.next_values()
        )

    @staticmethod
    def next_after_feed(fields: dict[str, str | None]) -> dict[str, str | None]:
        """Flour and ratio stay prefilled with the last feed; the note is cleared."""
        return {
            "next_flour": fields["flour"],
            "next_ratio": fields["ratio"],
            "next_note": None,
        }

    def edit_fields_for(
        self, feed_id: str | None, history: list[dict]
    ) -> dict[str, str | None]:
        """Correction fields of one feed; entries from before the fork use the archive."""
        feed = next((item for item in history if item.get("id") == feed_id), None)
        archived = next(
            (record for record in self.archive.records if record.get("id") == feed_id),
            {},
        )
        if feed is None:
            return dict.fromkeys(EDIT_KEYS.values())
        return {
            key: feed.get(field) if field in feed else archived.get(field)
            for field, key in EDIT_KEYS.items()
        }

    def _prefilled(self, data: dict[str, Any], records: list[dict]) -> dict[str, Any]:
        current = {field: data.get(NEXT_KEYS[field]) for field in ("flour", "ratio")}
        filled = prefill_next(current, latest_for(records, self.entry.entry_id))
        return {**data, **{NEXT_KEYS[field]: value for field, value in filled.items()}}

    async def async_load_archive(self) -> None:
        """Import this starter's history once and prefill flour/ratio."""
        if not self.data.get("archive_imported"):
            history = list(self.data.get("feed_history", []))
            records = await self.archive.async_update(
                lambda records: import_history(
                    records, self.entry.entry_id, self.entry.title, history
                )
            )
        else:
            records = await self.archive.async_load()
        data = self._prefilled({**self.data, "archive_imported": True}, records)
        data |= self.edit_fields_for(
            data.get("selected_feed_id"), data.get("feed_history", [])
        )
        if data != self.data:
            await self._commit(data)

    async def async_archive_feed(self, feed: dict[str, Any]) -> None:
        """Add one freshly recorded feed to the archive."""
        record = archive_record(self.entry.entry_id, self.entry.title, feed)
        await self.archive.async_update(lambda records: add_record(records, record))

    async def async_archive_change(self, feed_id: str, **changes: Any) -> None:
        """Change an archive record if it exists."""

        def apply(records: list[dict]) -> list[dict]:
            try:
                return update_record(records, feed_id, **changes)
            except ValueError:
                _LOGGER.debug("Feed %s not in archive; change skipped", feed_id)
                return records

        await self.archive.async_update(apply)

    async def async_archive_delete(self, feed_id: str) -> None:
        """Delete an archive record (no-op if absent)."""
        await self.archive.async_update(
            lambda records: delete_record(records, feed_id)
        )

    async def set_next_field(self, field: FeedField, value: str) -> None:
        """Set the flour, ratio or note used by the next feed."""
        if field not in NEXT_KEYS:
            raise ValueError(f"Unknown feed field: {field}")
        data = {**self.data, NEXT_KEYS[field]: _clean(value)}
        await self._commit(data)

    async def set_edit_field(self, field: FeedField, value: str) -> None:
        """Stage flour, ratio or note for the selected feed's correction."""
        if field not in EDIT_KEYS:
            raise ValueError(f"Unknown feed field: {field}")
        await self._commit({**self.data, EDIT_KEYS[field]: _clean(value)})

    async def apply_feed_correction(self) -> None:
        """Write the staged time and fields into the selected feed.

        Only a changed time goes through the time correction, which also resets
        reminders, snooze and delays; a field-only fix leaves them alone.
        """
        selected = self.selected_feed()
        if selected is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="select_feed_and_time"
            )
        if _minute(self.data.get("feed_edit_at")) != _minute(selected.get("fed_at")):
            await self.apply_selected_feed_edit()
        await self.update_feed(
            selected["id"],
            **{field: self.data.get(key) or "" for field, key in EDIT_KEYS.items()},
        )

    async def update_feed(
        self,
        feed_id: str,
        *,
        fed_at: datetime | None = None,
        flour: str | None = None,
        ratio: str | None = None,
        note: str | None = None,
    ) -> None:
        """Correct one feed in starter history (if present) and archive.

        Only given fields change; an empty string clears a field.
        """
        in_history = any(
            item.get("id") == feed_id for item in self.data.get("feed_history", [])
        )
        in_archive = any(
            record.get("id") == feed_id for record in await self.archive.async_load()
        )
        if not in_history and not in_archive:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="feed_not_found"
            )
        changes: dict[str, Any] = {
            field: _clean(value)
            for field, value in (("flour", flour), ("ratio", ratio), ("note", note))
            if value is not None
        }
        if fed_at is not None:
            if in_history:
                # Upstream correction path: recalculates schedule and archive fed_at.
                await self.select_feed(feed_id)
                await self.set_feed_edit_at(fed_at)
                await self.apply_selected_feed_edit()
            else:
                if fed_at.tzinfo is None:
                    fed_at = fed_at.replace(tzinfo=dt_util.get_default_time_zone())
                changes["fed_at"] = dt_util.as_utc(fed_at).isoformat()

        def changed(history: list[dict]) -> list[dict]:
            return [
                {**item, **changes} if item.get("id") == feed_id else item
                for item in history
            ]

        feed = next(
            (
                item
                for item in changed(self.data.get("feed_history", []))
                if item.get("id") == feed_id
            ),
            None,
        )

        def apply(records: list[dict]) -> list[dict]:
            if feed is not None and not any(r.get("id") == feed_id for r in records):
                records = add_record(
                    records, archive_record(self.entry.entry_id, self.entry.title, feed)
                )
            try:
                return update_record(records, feed_id, **changes)
            except ValueError:
                return records

        records = await self.archive.async_update(apply)
        # Read state after the archive write: other changes may have landed meanwhile.
        data = {
            **self.data,
            "feed_history": changed(self.data.get("feed_history", [])),
        }
        data = self._prefilled(data, records)
        if feed_id == data.get("selected_feed_id"):
            # Keep the staged correction in step, or the next apply would undo this change.
            data |= self.edit_fields_for(feed_id, data["feed_history"])
        if data != self.data:
            await self._commit(data)
