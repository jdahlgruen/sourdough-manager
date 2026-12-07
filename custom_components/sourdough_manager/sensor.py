"""Timestamp sensors."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.helpers.entity import EntityCategory

from .archive_sensor import archive_sensors
from .const import (
    CONF_AUDIO_INTERVAL,
    CONF_AUDIO_LEAD_TIME,
    CONF_AUDIO_TARGETS,
    CONF_AUDIO_TTS_ENTITY,
    CONF_AUDIO_VOLUME,
    CONF_BENCH_INTERVAL,
    CONF_BENCH_PREFERRED_TIME,
    CONF_CONFIRM_FEED,
    CONF_DUE_SOON,
    CONF_FRIDGE_INTERVAL,
    CONF_FRIDGE_PREFERRED_TIME,
    CONF_HOLIDAY_MODE_ENTITY,
    CONF_HOLIDAY_MODE_POLICY,
    CONF_LIGHT_COLOR,
    CONF_LIGHT_FLASH_COUNT,
    CONF_LIGHT_GAP_SECONDS,
    CONF_LIGHT_PULSE_SECONDS,
    CONF_LIGHT_TARGETS,
    CONF_NOTIFICATION_TARGETS,
    CONF_OCCUPANCY_AUDIO_ONLY,
    CONF_OCCUPANCY_ENTITY,
    CONF_OVERDUE_INTERVAL,
    CONF_PREFERRED_TIME,
    CONF_PREFERRED_TIME_ENABLED,
    CONF_QUIET_END,
    CONF_QUIET_HOURS_ENABLED,
    CONF_QUIET_START,
    DEFAULT_AUDIO_INTERVAL,
    DEFAULT_AUDIO_LEAD_TIME,
    DEFAULT_AUDIO_VOLUME,
    DEFAULT_BENCH_INTERVAL,
    DEFAULT_DUE_SOON,
    DEFAULT_FRIDGE_INTERVAL,
    DEFAULT_HOLIDAY_MODE_ENTITY,
    DEFAULT_HOLIDAY_MODE_POLICY,
    DEFAULT_LIGHT_COLOR,
    DEFAULT_LIGHT_FLASH_COUNT,
    DEFAULT_LIGHT_GAP_SECONDS,
    DEFAULT_LIGHT_PULSE_SECONDS,
    DEFAULT_OCCUPANCY_ENTITY,
    DEFAULT_OVERDUE_INTERVAL,
    DEFAULT_PREFERRED_TIME,
    DEFAULT_QUIET_END,
    DEFAULT_QUIET_START,
    LOCATION_FRIDGE,
)
from .entity import StarterEntity
from .models import overdue_hours, parse_datetime


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up timestamp sensors."""
    async_add_entities(
        [
            LastFedSensor(entry.runtime_data),
            NextFeedDueSensor(entry.runtime_data),
            DurationSettingSensor(
                entry.runtime_data,
                "bench_feed_frequency",
                CONF_BENCH_INTERVAL,
                DEFAULT_BENCH_INTERVAL,
            ),
            DurationSettingSensor(
                entry.runtime_data,
                "fridge_feed_frequency",
                CONF_FRIDGE_INTERVAL,
                DEFAULT_FRIDGE_INTERVAL,
            ),
            DurationSettingSensor(
                entry.runtime_data,
                "reminder_lead_time",
                CONF_DUE_SOON,
                DEFAULT_DUE_SOON,
            ),
            NotificationTargetsSensor(entry.runtime_data),
            OverdueIntervalSensor(entry.runtime_data),
            QuietHoursSensor(entry.runtime_data),
            FeedConfirmationSensor(entry.runtime_data),
            LastReminderSentSensor(entry.runtime_data),
            AudioStatusSensor(entry.runtime_data),
            AudioTtsSensor(entry.runtime_data),
            AudioTargetsSensor(entry.runtime_data),
            DurationSettingSensor(
                entry.runtime_data,
                "audio_lead_time",
                CONF_AUDIO_LEAD_TIME,
                DEFAULT_AUDIO_LEAD_TIME,
            ),
            AudioIntervalSensor(entry.runtime_data),
            AudioVolumeSensor(entry.runtime_data),
            LastAudioReminderSensor(entry.runtime_data),
            LightTargetsSensor(entry.runtime_data),
            LightColorSensor(entry.runtime_data),
            LightTimingSensor(entry.runtime_data),
            LastLightReminderSensor(entry.runtime_data),
            PreferredFeedTimeSensor(entry.runtime_data),
            FeedHistorySensor(entry.runtime_data),
            ScheduleStatusSensor(entry.runtime_data),
            NextReminderSensor(entry.runtime_data),
            ReminderChannelsSensor(entry.runtime_data),
            DisruptiveReminderCountSensor(entry.runtime_data),
            HolidayModePolicySensor(entry.runtime_data),
            AudioOccupancyPolicySensor(entry.runtime_data),
            *archive_sensors(entry.runtime_data),
        ]
    )


class LastFedSensor(StarterEntity, SensorEntity):
    """Last recorded feeding."""

    _attr_translation_key = "last_fed"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator):
        super().__init__(coordinator, "last_fed")

    @property
    def native_value(self):
        return parse_datetime(self.coordinator.data.get("last_fed"))


class NextFeedDueSensor(StarterEntity, SensorEntity):
    """Next feeding due time."""

    _attr_translation_key = "next_feed_due"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator):
        super().__init__(coordinator, "next_feed_due")

    @property
    def native_value(self):
        return self.coordinator.next_due()

    @property
    def extra_state_attributes(self):
        return {
            "overdue_hours": overdue_hours(self.coordinator.next_due()),
            "location": self.coordinator.data["location"],
            "location_changed_at": self.coordinator.data.get("location_changed_at"),
            "one_off_override": self.coordinator.data.get("deadline_override"),
        }


class PreferredFeedTimeSensor(StarterEntity, SensorEntity):
    """Display the configured preferred feeding time."""

    _attr_translation_key = "preferred_feed_time"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "preferred_feed_time")

    @property
    def native_value(self):
        if not bool(
            self.coordinator.option(CONF_PREFERRED_TIME_ENABLED, False)
        ):
            return self.coordinator.texts.get("disabled")
        option_key = (
            CONF_FRIDGE_PREFERRED_TIME
            if self.coordinator.data["location"] == LOCATION_FRIDGE
            else CONF_BENCH_PREFERRED_TIME
        )
        value = self.coordinator.option(
            option_key,
            self.coordinator.option(CONF_PREFERRED_TIME, DEFAULT_PREFERRED_TIME),
        )
        return self.coordinator.texts.clock(value)

    @property
    def extra_state_attributes(self):
        fallback = self.coordinator.option(
            CONF_PREFERRED_TIME, DEFAULT_PREFERRED_TIME
        )
        return {
            "enabled": bool(
                self.coordinator.option(CONF_PREFERRED_TIME_ENABLED, False)
            ),
            "bench": self.coordinator.option(
                CONF_BENCH_PREFERRED_TIME, fallback
            ),
            "refrigerator": self.coordinator.option(
                CONF_FRIDGE_PREFERRED_TIME, fallback
            ),
        }


class FeedHistorySensor(StarterEntity, SensorEntity):
    """Expose a compact bounded feeding history."""

    _attr_translation_key = "feed_history"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "feed_history")

    @property
    def native_value(self):
        return len(self.coordinator.data.get("feed_history", []))

    @property
    def extra_state_attributes(self):
        return {"feeds": list(self.coordinator.data.get("feed_history", []))}


class ScheduleStatusSensor(StarterEntity, SensorEntity):
    """Expose one simple state for dashboards and automations."""

    _attr_translation_key = "schedule_status"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [
        "on_schedule",
        "due_today",
        "due_soon",
        "overdue",
        "holiday",
        "holiday_push_suppressed",
        "snoozed",
        "quiet_hours",
        "silent_until_feed",
        "reminders_disabled",
    ]

    def __init__(self, coordinator):
        super().__init__(coordinator, "schedule_status")

    @property
    def native_value(self):
        return self.coordinator.schedule_status()


class NextReminderSensor(StarterEntity, SensorEntity):
    """Expose the next scheduled push or audio reminder."""

    _attr_translation_key = "next_reminder"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator):
        super().__init__(coordinator, "next_reminder")

    @property
    def native_value(self):
        values = [
            value
            for value in self.coordinator.next_reminder_times().values()
            if value is not None
        ]
        return min(values) if values else None

    @property
    def extra_state_attributes(self):
        values = self.coordinator.next_reminder_times()
        return {
            key: value.isoformat() if value else None
            for key, value in values.items()
        }


class ReminderChannelsSensor(StarterEntity, SensorEntity):
    """Summarise reminder channel availability."""

    _attr_translation_key = "reminder_channels"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "reminder_channels")

    @property
    def native_value(self):
        enabled = [
            channel
            for channel in ("push", "audio", "light")
            if self.coordinator.channel_enabled(channel)
        ]
        return (
            ", ".join(self.coordinator.texts.channel(channel) for channel in enabled)
            if enabled
            else self.coordinator.texts.get("none")
        )

    @property
    def extra_state_attributes(self):
        return {
            channel: self.coordinator.channel_enabled(channel)
            for channel in ("push", "audio", "light")
        }


class DisruptiveReminderCountSensor(StarterEntity, SensorEntity):
    """Count disruptive reminder cycles since the last feed."""

    _attr_translation_key = "disruptive_reminder_count"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "disruptive_reminder_count")

    @property
    def native_value(self):
        return int(self.coordinator.data.get("disruptive_reminder_count", 0))


class HolidayModePolicySensor(StarterEntity, SensorEntity):
    """Display the configured Holiday Mode reminder policy."""

    _attr_translation_key = "holiday_mode_policy"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "holiday_mode_policy")

    @property
    def native_value(self):
        return self.coordinator.option(
            CONF_HOLIDAY_MODE_POLICY, DEFAULT_HOLIDAY_MODE_POLICY
        )

    @property
    def extra_state_attributes(self):
        return {
            "entity_id": self.coordinator.option(
                CONF_HOLIDAY_MODE_ENTITY, DEFAULT_HOLIDAY_MODE_ENTITY
            ),
            "active": self.coordinator.holiday_mode_active(),
        }


class AudioOccupancyPolicySensor(StarterEntity, SensorEntity):
    """Display whether audio reminders require occupancy."""

    _attr_translation_key = "audio_occupancy_policy"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "audio_occupancy_policy")

    @property
    def native_value(self):
        return (
            self.coordinator.texts.get("only_while_occupied")
            if bool(self.coordinator.option(CONF_OCCUPANCY_AUDIO_ONLY, False))
            else self.coordinator.texts.get("always")
        )

    @property
    def extra_state_attributes(self):
        return {
            "entity_id": self.coordinator.option(
                CONF_OCCUPANCY_ENTITY, DEFAULT_OCCUPANCY_ENTITY
            ),
            "occupied": self.coordinator.occupancy_allows_audio(),
        }


class DurationSettingSensor(StarterEntity, SensorEntity):
    """A human-friendly configured duration."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, key, option_key, default):
        super().__init__(coordinator, key)
        self._attr_translation_key = key
        self._option_key = option_key
        self._default = default

    @property
    def native_value(self):
        return self.coordinator.texts.duration(
            float(self.coordinator.option(self._option_key, self._default))
        )

    @property
    def extra_state_attributes(self):
        return {
            "hours": float(self.coordinator.option(self._option_key, self._default))
        }


class NotificationTargetsSensor(StarterEntity, SensorEntity):
    """Configured reminder recipients."""

    _attr_translation_key = "notification_targets"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "notification_targets")

    @property
    def native_value(self):
        targets = self.coordinator.option(CONF_NOTIFICATION_TARGETS, [])
        if isinstance(targets, str):
            targets = [targets]
        if not targets:
            return self.coordinator.texts.get("not_configured")
        names = [
            self.hass.states.get(entity_id).name
            if self.hass.states.get(entity_id)
            else entity_id
            for entity_id in targets
        ]
        return ", ".join(names)[:255]

    @property
    def extra_state_attributes(self):
        targets = self.coordinator.option(CONF_NOTIFICATION_TARGETS, [])
        return {"entity_ids": [targets] if isinstance(targets, str) else targets}


class OverdueIntervalSensor(DurationSettingSensor):
    """Configured repeat interval for overdue reminders."""

    def __init__(self, coordinator):
        StarterEntity.__init__(self, coordinator, "overdue_reminder_interval")
        self._attr_translation_key = "overdue_reminder_interval"

    @property
    def native_value(self):
        minutes = float(
            self.coordinator.option(
                CONF_OVERDUE_INTERVAL, DEFAULT_OVERDUE_INTERVAL
            )
        )
        return self.coordinator.texts.duration(minutes / 60)

    @property
    def extra_state_attributes(self):
        return {
            "minutes": float(
                self.coordinator.option(
                    CONF_OVERDUE_INTERVAL, DEFAULT_OVERDUE_INTERVAL
                )
            )
        }


class QuietHoursSensor(StarterEntity, SensorEntity):
    """Configured notification quiet period."""

    _attr_translation_key = "quiet_hours"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "quiet_hours")

    @property
    def native_value(self):
        if not bool(self.coordinator.option(CONF_QUIET_HOURS_ENABLED, False)):
            return self.coordinator.texts.get("disabled")
        return self.coordinator.texts.clock_range(
            self.coordinator.option(CONF_QUIET_START, DEFAULT_QUIET_START),
            self.coordinator.option(CONF_QUIET_END, DEFAULT_QUIET_END),
        )


class FeedConfirmationSensor(StarterEntity, SensorEntity):
    """Whether feed confirmation notifications are enabled."""

    _attr_translation_key = "feed_confirmation"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "feed_confirmation")

    @property
    def native_value(self):
        return (
            self.coordinator.texts.get("enabled")
            if bool(self.coordinator.option(CONF_CONFIRM_FEED, False))
            else self.coordinator.texts.get("disabled")
        )


class LastReminderSentSensor(StarterEntity, SensorEntity):
    """Timestamp of the most recent feeding reminder."""

    _attr_translation_key = "last_reminder_sent"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "last_reminder_sent")

    @property
    def native_value(self):
        return parse_datetime(self.coordinator.data.get("last_reminder_sent_at"))


class AudioStatusSensor(StarterEntity, SensorEntity):
    """Whether spoken reminders are enabled."""

    _attr_translation_key = "audio_reminders"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "audio_reminders")

    @property
    def native_value(self):
        return (
            self.coordinator.texts.get("enabled")
            if self.coordinator.channel_enabled("audio")
            else self.coordinator.texts.get("disabled")
        )


class AudioTtsSensor(StarterEntity, SensorEntity):
    """Configured text-to-speech provider."""

    _attr_translation_key = "audio_tts_provider"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "audio_tts_provider")

    @property
    def native_value(self):
        entity_id = self.coordinator.option(CONF_AUDIO_TTS_ENTITY, None)
        if not entity_id:
            return self.coordinator.texts.get("not_configured")
        state = self.hass.states.get(entity_id)
        return state.name if state else entity_id


class AudioTargetsSensor(StarterEntity, SensorEntity):
    """Configured spoken reminder targets."""

    _attr_translation_key = "audio_targets"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "audio_targets")

    @property
    def native_value(self):
        targets = self.coordinator.option(CONF_AUDIO_TARGETS, [])
        if isinstance(targets, str):
            targets = [targets]
        if not targets:
            return self.coordinator.texts.get("not_configured")
        names = [
            self.hass.states.get(entity_id).name
            if self.hass.states.get(entity_id)
            else entity_id
            for entity_id in targets
        ]
        return ", ".join(names)[:255]


class AudioIntervalSensor(OverdueIntervalSensor):
    """Configured repeat interval for spoken reminders."""

    def __init__(self, coordinator):
        StarterEntity.__init__(self, coordinator, "audio_reminder_interval")
        self._attr_translation_key = "audio_reminder_interval"

    @property
    def native_value(self):
        minutes = float(
            self.coordinator.option(CONF_AUDIO_INTERVAL, DEFAULT_AUDIO_INTERVAL)
        )
        return self.coordinator.texts.duration(minutes / 60)

    @property
    def extra_state_attributes(self):
        return {
            "minutes": float(
                self.coordinator.option(
                    CONF_AUDIO_INTERVAL, DEFAULT_AUDIO_INTERVAL
                )
            )
        }


class AudioVolumeSensor(StarterEntity, SensorEntity):
    """Configured spoken reminder volume."""

    _attr_translation_key = "audio_volume"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "audio_volume")

    @property
    def native_value(self):
        volume = float(
            self.coordinator.option(
                CONF_AUDIO_VOLUME, DEFAULT_AUDIO_VOLUME
            )
        )
        return f"{volume:g}%"


class LastAudioReminderSensor(StarterEntity, SensorEntity):
    """Timestamp of the most recent spoken reminder."""

    _attr_translation_key = "last_audio_reminder"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "last_audio_reminder")

    @property
    def native_value(self):
        return parse_datetime(
            self.coordinator.data.get("last_audio_reminder_at")
        )


class LightTargetsSensor(StarterEntity, SensorEntity):
    """Configured visual reminder targets."""

    _attr_translation_key = "light_targets"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "light_targets")

    @property
    def native_value(self):
        targets = self.coordinator.option(CONF_LIGHT_TARGETS, [])
        if isinstance(targets, str):
            targets = [targets]
        if not targets:
            return self.coordinator.texts.get("not_configured")
        names = [
            self.hass.states.get(entity_id).name
            if self.hass.states.get(entity_id)
            else entity_id
            for entity_id in targets
        ]
        return ", ".join(names)[:255]


class LastLightReminderSensor(StarterEntity, SensorEntity):
    """Timestamp of the most recent light reminder."""

    _attr_translation_key = "last_light_reminder"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "last_light_reminder")

    @property
    def native_value(self):
        return parse_datetime(
            self.coordinator.data.get("last_light_reminder_at")
        )


class LightColorSensor(StarterEntity, SensorEntity):
    """Configured visual reminder colour."""

    _attr_translation_key = "light_color"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "light_color")

    @property
    def native_value(self):
        red, green, blue = self.coordinator.option(
            CONF_LIGHT_COLOR, DEFAULT_LIGHT_COLOR
        )
        return f"RGB {red}, {green}, {blue}"


class LightTimingSensor(StarterEntity, SensorEntity):
    """Configured light reminder timing."""

    _attr_translation_key = "light_timing"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "light_timing")

    @property
    def native_value(self):
        count = int(
            self.coordinator.option(
                CONF_LIGHT_FLASH_COUNT, DEFAULT_LIGHT_FLASH_COUNT
            )
        )
        pulse = float(
            self.coordinator.option(
                CONF_LIGHT_PULSE_SECONDS, DEFAULT_LIGHT_PULSE_SECONDS
            )
        )
        gap = float(
            self.coordinator.option(
                CONF_LIGHT_GAP_SECONDS, DEFAULT_LIGHT_GAP_SECONDS
            )
        )
        return self.coordinator.texts.get(
            "light_timing", count=count, pulse=f"{pulse:g}", gap=f"{gap:g}"
        )
