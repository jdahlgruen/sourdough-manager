"""Sensors backed by the persistent feed archive."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .archive import latest_for, sorted_newest_first
from .const import DOMAIN, MAX_ARCHIVE_ATTRIBUTE, SIGNAL_ARCHIVE_UPDATED
from .entity import StarterEntity


def archive_sensors(coordinator) -> list[SensorEntity]:
    """Sensors added by sensor.async_setup_entry."""
    return [
        CurrentFeedFieldSensor(coordinator, "flour"),
        CurrentFeedFieldSensor(coordinator, "ratio"),
        FeedArchiveSensor(coordinator),
    ]


class ArchiveSensorBase(StarterEntity, SensorEntity):
    """Refresh whenever the shared archive changes (any starter)."""

    @property
    def _records(self) -> list[dict]:
        return self.hass.data[DOMAIN]["archive"].records

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_ARCHIVE_UPDATED, self.async_write_ha_state
            )
        )


class CurrentFeedFieldSensor(ArchiveSensorBase):
    """Flour or ratio of this starter's newest archived feed."""

    def __init__(self, coordinator, field: str) -> None:
        key = f"current_{field}"
        super().__init__(coordinator, key)
        self._field = field
        self._attr_translation_key = key

    @property
    def native_value(self) -> str | None:
        latest = latest_for(self._records, self.coordinator.entry.entry_id)
        return latest.get(self._field) if latest else None


class FeedArchiveSensor(ArchiveSensorBase):
    """Archived feeds of all starters, kept out of the recorder.

    The state counts every archived feed; the attribute holds the newest ones.
    """

    _attr_translation_key = "feed_archive"
    _unrecorded_attributes = frozenset({"feeds"})

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "feed_archive")

    @property
    def native_value(self) -> int:
        return len(self._records)

    @property
    def extra_state_attributes(self) -> dict:
        # shortcut: every starter's sensor sends the newest MAX_ARCHIVE_ATTRIBUTE
        # feeds to the frontend; add paging if older feeds must show on dashboards.
        return {"feeds": sorted_newest_first(self._records)[:MAX_ARCHIVE_ATTRIBUTE]}
