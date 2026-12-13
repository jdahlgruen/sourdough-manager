"""Ratio parts (starter, flour, water) as numbers; the ratio stays stored as text."""
from __future__ import annotations

from typing import Literal

from homeassistant.components.number import NumberEntity, NumberMode

from .archive import parse_ratio, with_ratio_part
from .entity import StarterEntity

PARTS = ("starter", "flour", "water")
Target = Literal["next", "edit"]


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the ratio part numbers."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            RatioPartNumber(coordinator, target, index)
            for target in ("next", "edit")
            for index in range(3)
        ]
    )


class RatioPartNumber(StarterEntity, NumberEntity):
    """One part of the next feed's ratio, or of the feed being corrected."""

    _attr_native_min_value = 0
    _attr_native_max_value = 50
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, target: Target, index: int) -> None:
        key = f"{target}_ratio_{PARTS[index]}"
        super().__init__(coordinator, key)
        self._attr_translation_key = key
        self._target = target
        self._index = index

    @property
    def _ratio(self) -> str | None:
        return self.coordinator.data.get(f"{self._target}_ratio")

    @property
    def available(self) -> bool:
        if self._target == "edit" and self.coordinator.selected_feed() is None:
            return False
        return super().available

    @property
    def native_value(self) -> float | None:
        parts = parse_ratio(self._ratio)
        return parts[self._index] if parts else None

    async def async_set_native_value(self, value: float) -> None:
        ratio = with_ratio_part(self._ratio, self._index, value)
        if self._target == "next":
            await self.coordinator.set_next_field("ratio", ratio)
        else:
            await self.coordinator.set_edit_field("ratio", ratio)
