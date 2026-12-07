"""Translatable runtime texts for notifications, speech, calendar and sensors.

Texts live in the ``common`` section of the translation files. This module is
kept free of Home Assistant imports at module level so it can be tested on its
own; only ``async_load_texts`` touches Home Assistant.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, time
from typing import Any

DOMAIN = "sourdough_manager"


def strip_prefix(flat: dict[str, str], domain: str) -> dict[str, str]:
    """Return ``common`` translations of one domain without their prefix."""
    prefix = f"component.{domain}.common."
    return {
        key.removeprefix(prefix): value
        for key, value in flat.items()
        if key.startswith(prefix)
    }


def merge_with_fallback(
    selected: dict[str, str], english: dict[str, str]
) -> dict[str, str]:
    """Overlay non-empty selected-language texts onto the English texts."""
    merged = dict(english)
    merged.update({key: value for key, value in selected.items() if key and value})
    return merged


def _parse_clock(value: str | time) -> time:
    if isinstance(value, time):
        return value.replace(tzinfo=None)
    return time.fromisoformat(value)


@dataclass(frozen=True)
class Texts:
    """Resolved runtime texts for one language."""

    strings: dict[str, str]

    def get(self, key: str, **placeholders: Any) -> str:
        """Return one text with its placeholders filled in."""
        return self.strings[key].format(**placeholders)

    def duration(self, hours: float) -> str:
        """Format an hour value as a concise human-friendly duration."""
        total_minutes = round(hours * 60)
        days, remaining_minutes = divmod(total_minutes, 24 * 60)
        whole_hours, minutes = divmod(remaining_minutes, 60)
        parts = [
            self.get(f"duration_{unit}" if value == 1 else f"duration_{unit}s", count=value)
            for value, unit in ((days, "day"), (whole_hours, "hour"), (minutes, "minute"))
            if value
        ]
        return " ".join(parts) or self.get("duration_disabled")

    def _strftime(self, value: datetime | time, pattern_key: str, period_prefix: str) -> str:
        """strftime with %p (and for dates %a/%b) taken from the texts, not the locale."""

        def localize(match: re.Match[str]) -> str:
            code = match.group(1)
            if code == "p":
                text = self.get(
                    f"{period_prefix}_am" if value.hour < 12 else f"{period_prefix}_pm"
                )
            elif code == "a" and isinstance(value, datetime):
                text = self.get(f"weekday_short_{value.weekday()}")
            elif code == "b" and isinstance(value, datetime):
                text = self.get(f"month_short_{value.month}")
            else:
                return match.group(0)
            return text.replace("%", "%%")

        return value.strftime(re.sub(r"%(.)", localize, self.get(pattern_key)))

    def time_of_day(self, local: datetime) -> str:
        """Format a local time of day as used in notifications and the calendar."""
        return self._strftime(local, "time_format", "time")

    def due_at(self, local: datetime) -> str:
        """Format a local due time with weekday, day and month."""
        return self.get(
            "due_format",
            time=self.time_of_day(local),
            weekday=self.get(f"weekday_{local.weekday()}"),
            day=local.day,
            month=self.get(f"month_{local.month}"),
        )

    def clock(self, value: str | time) -> str:
        """Format a stored time-selector value as a short clock time."""
        return self._strftime(_parse_clock(value), "clock_format", "clock")

    def clock_range(self, start: str | time, end: str | time) -> str:
        """Format a start/end clock range such as quiet hours."""
        return self.get("clock_range", start=self.clock(start), end=self.clock(end))

    def location(self, value: str) -> str:
        """Return the display name of a storage location, or the raw value."""
        return self.strings.get(f"location_{value}", value)

    def feed_option_label(self, local: datetime, location: str | None) -> str:
        """Label of one feed in the feed-to-edit select."""
        place = "refrigerator" if location == "refrigerator" else "bench"
        return self.get(
            "feed_option_label",
            when=self._strftime(local, "feed_option_format", "time"),
            location=self.get(f"feed_option_location_{place}"),
        )

    def channel(self, value: str) -> str:
        """Return the display name of a reminder channel."""
        return self.get(f"channel_{value}")

    def overdue_copy(self, starter: str, hours_overdue: float) -> tuple[str, str]:
        """Return title and message describing time elapsed since feeding was due."""
        if hours_overdue < 2:
            stage = 1
        elif hours_overdue < 12:
            stage = 2
        elif hours_overdue < 24:
            stage = 3
        else:
            stage = 4
        delay = self.duration(hours_overdue)
        return (
            self.get(f"overdue_{stage}_title", starter=starter, delay=delay),
            self.get(f"overdue_{stage}_message", starter=starter, delay=delay),
        )


async def async_load_texts(hass: Any) -> Texts:
    """Load ``common`` texts for the configured language with English fallback."""
    from homeassistant.helpers.translation import async_get_translations

    english = strip_prefix(
        await async_get_translations(hass, "en", "common", {DOMAIN}), DOMAIN
    )
    language = hass.config.language or "en"
    if language == "en":
        return Texts(english)
    selected = strip_prefix(
        await async_get_translations(hass, language, "common", {DOMAIN}), DOMAIN
    )
    return Texts(merge_with_fallback(selected, english))

