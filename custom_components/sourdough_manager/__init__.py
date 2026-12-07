"""Sourdough Manager integration."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er

from .archive import ArchiveStore
from .const import (
    DOMAIN,
    MAX_FLOUR_LENGTH,
    MAX_NOTE_LENGTH,
    MAX_RATIO_LENGTH,
    OBSOLETE_ENTITY_KEYS,
    PLATFORMS,
)
from .coordinator import SourdoughCoordinator

FEED_FIELD_SCHEMA = {
    vol.Optional("flour"): vol.All(cv.string, vol.Length(max=MAX_FLOUR_LENGTH)),
    vol.Optional("ratio"): vol.All(cv.string, vol.Length(max=MAX_RATIO_LENGTH)),
    vol.Optional("note"): vol.All(cv.string, vol.Length(max=MAX_NOTE_LENGTH)),
}

SERVICE_SCHEMA = vol.Schema(
    {
        vol.Required("config_entry_id"): cv.string,
        vol.Optional("fed_at"): cv.datetime,
        **FEED_FIELD_SCHEMA,
    }
)

UPDATE_FEED_SCHEMA = vol.Schema(
    {
        vol.Required("config_entry_id"): cv.string,
        vol.Required("feed_id"): cv.string,
        vol.Optional("fed_at"): cv.datetime,
        **FEED_FIELD_SCHEMA,
    }
)

SET_NEXT_DUE_SCHEMA = vol.Schema(
    {
        vol.Required("config_entry_id"): cv.string,
        vol.Required("due_at"): cv.datetime,
    }
)


def _coordinator(hass: HomeAssistant, call: ServiceCall) -> SourdoughCoordinator:
    """Return the loaded starter named by an action call."""
    entry = hass.config_entries.async_get_entry(call.data["config_entry_id"])
    if entry is None or entry.domain != DOMAIN or entry.runtime_data is None:
        raise ServiceValidationError("Unknown Sourdough Manager config entry")
    return entry.runtime_data


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the retrospective feed action."""
    hass.data.setdefault(DOMAIN, {})["archive"] = ArchiveStore(hass)

    async def record_feed(call: ServiceCall) -> None:
        await _coordinator(hass, call).record_feed(
            call.data.get("fed_at"),
            flour=call.data.get("flour"),
            ratio=call.data.get("ratio"),
            note=call.data.get("note"),
        )

    hass.services.async_register(
        DOMAIN, "record_feed", record_feed, schema=SERVICE_SCHEMA
    )

    async def update_feed(call: ServiceCall) -> None:
        await _coordinator(hass, call).update_feed(
            call.data["feed_id"],
            fed_at=call.data.get("fed_at"),
            flour=call.data.get("flour"),
            ratio=call.data.get("ratio"),
            note=call.data.get("note"),
        )

    hass.services.async_register(
        DOMAIN, "update_feed", update_feed, schema=UPDATE_FEED_SCHEMA
    )

    async def set_next_feed_due(call: ServiceCall) -> None:
        await _coordinator(hass, call).set_next_feed_due(call.data["due_at"])

    hass.services.async_register(
        DOMAIN,
        "set_next_feed_due",
        set_next_feed_due,
        schema=SET_NEXT_DUE_SCHEMA,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up one starter."""
    coordinator = SourdoughCoordinator(hass, entry)
    await coordinator.async_load()
    entry.runtime_data = coordinator

    async def handle_notification_action(event) -> None:
        """Handle Companion App reminder actions for this starter."""
        action = event.data.get("action")
        if action == coordinator.feed_action:
            await coordinator.record_feed(protect_duplicate=True)
        elif action == coordinator.snooze_action:
            await coordinator.snooze()

    entry.async_on_unload(
        hass.bus.async_listen(
            "mobile_app_notification_action", handle_notification_action
        )
    )
    _remove_obsolete_entities(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


def _remove_obsolete_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove entities retired by the focused tracker redesign."""
    registry = er.async_get(hass)
    obsolete = [
        (platform, key)
        for key in OBSOLETE_ENTITY_KEYS
        for platform in ("sensor", "button", "number", "select")
    ]
    obsolete += [
        ("datetime", "last_fed_time"),
        ("datetime", "next_feed_deadline"),
        ("sensor", "missed_feed_count"),
    ]
    for platform, key in obsolete:
        if entity_id := registry.async_get_entity_id(
            platform, DOMAIN, f"{entry.entry_id}_{key}"
        ):
            registry.async_remove(entity_id)


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
