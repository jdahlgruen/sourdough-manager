"""Flour, ratio and note for the next feed, and for correcting a selected feed."""
from homeassistant.components.text import TextEntity

from .const import MAX_FLOUR_LENGTH, MAX_NOTE_LENGTH, MAX_RATIO_LENGTH
from .entity import StarterEntity


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the next-feed text entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            NextFeedFieldText(coordinator, "flour", MAX_FLOUR_LENGTH),
            NextFeedFieldText(coordinator, "ratio", MAX_RATIO_LENGTH),
            NextFeedFieldText(coordinator, "note", MAX_NOTE_LENGTH),
            EditFeedFieldText(coordinator, "flour", MAX_FLOUR_LENGTH),
            EditFeedFieldText(coordinator, "note", MAX_NOTE_LENGTH),
        ]
    )


class NextFeedFieldText(StarterEntity, TextEntity):
    """Free text applied to the next recorded feed."""

    def __init__(self, coordinator, field: str, max_length: int) -> None:
        key = f"next_{field}"
        super().__init__(coordinator, key)
        self._field = field
        self._key = key
        self._attr_translation_key = key
        self._attr_native_max = max_length

    @property
    def native_value(self) -> str:
        return self.coordinator.data.get(self._key) or ""

    async def async_set_value(self, value: str) -> None:
        await self.coordinator.set_next_field(self._field, value)


class EditFeedFieldText(NextFeedFieldText):
    """Flour or note staged for the selected feed's correction."""

    def __init__(self, coordinator, field: str, max_length: int) -> None:
        super().__init__(coordinator, field, max_length)
        key = f"edit_{field}"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}"
        self._key = key
        self._attr_translation_key = key

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.selected_feed() is not None

    async def async_set_value(self, value: str) -> None:
        await self.coordinator.set_edit_field(self._field, value)
