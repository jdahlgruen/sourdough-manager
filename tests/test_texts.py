"""Tests for translatable runtime texts."""
import asyncio
import importlib.util
import json
import string
import sys
from datetime import datetime, time
from pathlib import Path

import pytest

COMPONENT = Path(__file__).parents[1] / "custom_components/sourdough_manager"

texts_spec = importlib.util.spec_from_file_location(
    "sourdough_texts", COMPONENT / "texts.py"
)
texts = importlib.util.module_from_spec(texts_spec)
assert texts_spec.loader is not None
sys.modules[texts_spec.name] = texts
texts_spec.loader.exec_module(texts)

models_spec = importlib.util.spec_from_file_location(
    "sourdough_models_for_texts", COMPONENT / "models.py"
)
models = importlib.util.module_from_spec(models_spec)
assert models_spec.loader is not None
sys.modules[models_spec.name] = models
models_spec.loader.exec_module(models)


def _load(name: str) -> dict:
    return json.loads((COMPONENT / name).read_text(encoding="utf-8"))


EN_FILE = _load("translations/en.json")
DE_FILE = _load("translations/de.json")
EN = EN_FILE["common"]
DE = DE_FILE["common"]
T_EN = texts.Texts(EN)
T_DE = texts.Texts(texts.merge_with_fallback(DE, EN))


def _flatten(tree: dict, prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in tree.items():
        if isinstance(value, dict):
            flat.update(_flatten(value, f"{prefix}{key}."))
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def _placeholders(value: str) -> set[str]:
    return {field for _, field, _, _ in string.Formatter().parse(value) if field}


def test_duration_matches_upstream_en():
    assert T_EN.duration(26.5) == "1 day 2 hours 30 minutes"
    assert T_EN.duration(0) == "Disabled"
    for hours in (0, 0.25, 1, 1.5, 24, 25, 48.75, 168, 1 / 60, 0.004):
        assert T_EN.duration(hours) == models.human_duration(hours)


def test_duration_de():
    assert T_DE.duration(1) == "1 Stunde"
    assert T_DE.duration(48) == "2 Tage"
    assert T_DE.duration(26.5) == "1 Tag 2 Stunden 30 Minuten"
    assert T_DE.duration(0) == "Deaktiviert"


def test_due_at_de():
    assert T_DE.due_at(datetime(2026, 12, 12, 9, 2)) == "Samstag, 12. Dezember um 09:02"


def test_due_at_en_matches_upstream():
    assert T_EN.due_at(datetime(2026, 12, 12, 9, 2)) == "9:02 AM on Saturday, 12 December"
    for moment in (
        datetime(2026, 1, 5, 0, 0),
        datetime(2026, 7, 26, 12, 30),
        datetime(2026, 3, 1, 23, 59),
    ):
        assert T_EN.due_at(moment) == moment.strftime("%-I:%M %p on %A, %-d %B")


def _upstream_feed_label(local: datetime, location: str | None) -> str:
    """Upstream v1.14.0 select.py label, rendered in the C locale."""
    place = "Fridge" if location == "refrigerator" else "Bench"
    return f"{local:%a, %d %b %Y at %I:%M %p} — {place}"


def test_feed_option_label_en_matches_upstream():
    assert (
        T_EN.feed_option_label(datetime(2026, 12, 7, 8, 2), "bench")
        == "Mon, 07 Dec 2026 at 08:02 AM — Bench"
    )
    for moment, location in (
        (datetime(2026, 1, 5, 0, 0), "refrigerator"),
        (datetime(2026, 7, 26, 12, 30), "bench"),
        (datetime(2026, 3, 1, 23, 59), None),
        (datetime(2026, 9, 9, 9, 9), "refrigerator"),
        (datetime(2026, 5, 16, 13, 1), "unknown"),
    ):
        assert T_EN.feed_option_label(moment, location) == _upstream_feed_label(
            moment, location
        )


def test_feed_option_label_de():
    assert (
        T_DE.feed_option_label(datetime(2026, 12, 5, 8, 2), "bench")
        == "Sa., 05.12.2026 um 08:02 — Arbeitsplatte"
    )
    assert (
        T_DE.feed_option_label(datetime(2026, 3, 1, 21, 5), "refrigerator")
        == "So., 01.03.2026 um 21:05 — Kühlschrank"
    )


def test_feed_option_label_distinct_per_feed():
    first = datetime(2026, 12, 5, 8, 2)
    second = datetime(2026, 12, 5, 20, 2)
    assert T_EN.feed_option_label(first, "bench") != T_EN.feed_option_label(
        second, "bench"
    )


def test_time_matches_upstream_calendar_format():
    moment = datetime(2026, 12, 12, 21, 5)
    assert T_EN.time_of_day(moment) == moment.strftime("%-I:%M %p") == "9:05 PM"
    assert T_DE.time_of_day(moment) == "21:05"


def test_clock_and_range_match_upstream():
    for start, end in (("21:00:00", "07:00:00"), (time(0, 5), time(12, 0))):
        assert T_EN.clock_range(start, end) == models.human_clock_range(start, end)
    assert T_EN.clock("09:00:00") == "9:00 am"
    assert T_DE.clock("09:00:00") == "09:00"
    assert T_DE.clock_range("22:00:00", "07:00:00") == "22:00 bis 07:00"


def test_clock_matches_upstream_preferred_time_sensor():
    for value in ("09:00:00", "21:30:00", time(0, 5), time(12, 0)):
        assert T_EN.clock(value) == models.human_clock_range(value, value).split(" to ", 1)[0]


def test_overdue_stages():
    assert [T_EN.overdue_copy("Rye", h)[0] for h in (1, 5, 20, 30)] == [
        "Rye feeding is due",
        "Rye is waiting for a feed",
        "Rye is still waiting for a feed",
        "Rye feeding remains due",
    ]


def test_overdue_copy_matches_upstream():
    for hours in (0, 1, 1.99, 2, 5.5, 11.99, 12, 20, 23.99, 24, 30, 100):
        assert T_EN.overdue_copy("Rye", hours) == models.overdue_notification_copy(
            "Rye", hours
        )


def test_overdue_copy_de():
    title, message = T_DE.overdue_copy("Roggi", 5)
    assert title and message
    assert "Roggi" in title and "5 Stunden" in message


def test_get_formats_placeholders_and_raises_on_missing_key():
    assert T_EN.get("due_soon_title", starter="Rye") == "Rye feeding due soon"
    assert T_EN.get("action_fed_now") == "Fed now"
    with pytest.raises(KeyError):
        T_EN.get("does_not_exist")


def test_upstream_wording_for_runtime_texts():
    def get(key, **values):
        return T_EN.get(key, **values)

    assert get("due_soon_message", starter="Rye", due="9:02 AM on Saturday, 12 December") == (
        "Rye is due to be fed at 9:02 AM on Saturday, 12 December."
    )
    assert get("audio_lead_message", starter="Rye", remaining="2 hours") == (
        "Rye will be due for feeding in 2 hours."
    )
    assert get("confirm_title", starter="Rye") == "Rye feed recorded"
    assert get("confirm_message", starter="Rye") == "Rye was recorded as fed."
    assert get("test_title", title="X") == "TEST — X"
    assert get("test_message", message="Y") == "Test reminder. Y"
    assert get("action_snooze", duration="1 hour") == "Snooze 1 hour"
    assert get("calendar_summary", starter="Rye") == "Feed Rye"
    assert get("calendar_description") == "Scheduled by Sourdough Manager"
    assert get("calendar_due", time="9:02 AM") == "Due 9:02 AM"
    assert get("calendar_fed_summary", starter="Rye") == "Rye fed"
    assert get("calendar_storage", location="bench") == "Storage: bench"
    assert get("calendar_storage_late", location="bench", minutes="12") == (
        "Storage: bench; fed 12 minutes after due time"
    )
    assert get("not_configured") == "Not configured"
    assert get("only_while_occupied") == "Only while occupied"
    assert get("always") == "Always"
    assert get("enabled") == "Enabled"
    assert get("disabled") == "Disabled"
    assert get("none") == "None"
    assert get("light_timing", count="3", pulse="0.5", gap="1") == "3 × 0.5s, 1s gap"
    assert [T_EN.location(v) for v in ("bench", "refrigerator", "unknown")] == [
        "bench",
        "refrigerator",
        "unknown",
    ]
    assert T_EN.location("something_else") == "something_else"
    assert [T_EN.channel(v) for v in ("push", "audio", "light")] == ["push", "audio", "light"]


def test_exception_messages_match_upstream():
    messages = {key: value["message"] for key, value in EN_FILE["exceptions"].items()}
    assert messages == {
        "no_notification_targets": "No notification targets are configured for this starter",
        "audio_requirements_missing": "A text-to-speech provider and audio target are required",
        "no_audio_targets_available": "None of the configured audio targets are available",
        "feed_not_found": "The selected feed no longer exists",
        "select_feed_before_edit": "Select a feed before editing it",
        "select_feed_and_time": "Select a feed and corrected time first",
        "select_feed_before_delete": "Select a feed before deleting it",
        "delay_not_available": "The next feeding can only be delayed on its due date or while overdue",
        "record_feed_before_delay": "Record a feed before delaying its due time",
    }


def test_fallback_to_english():
    assert texts.merge_with_fallback({}, EN)["due_soon_title"] == EN["due_soon_title"]
    merged = texts.merge_with_fallback({"due_soon_title": "x", "": ""}, {"due_soon_title": "y", "a": "b"})
    assert merged == {"due_soon_title": "x", "a": "b"}


def test_strip_prefix():
    flat = {
        "component.sourdough_manager.common.due_soon_title": "A",
        "component.other.common.due_soon_title": "B",
        "component.sourdough_manager.entity.sensor.x.name": "C",
    }
    assert texts.strip_prefix(flat, "sourdough_manager") == {"due_soon_title": "A"}


def test_async_load_texts_merges_selected_language_with_english(monkeypatch):
    translation = pytest.importorskip("homeassistant.helpers.translation")
    calls = []

    async def fake_get_translations(hass, language, category, integrations=None):
        calls.append((language, category, set(integrations)))
        prefix = "component.sourdough_manager.common."
        source = {"en": EN, "de": {"due_soon_title": "{starter} bald fällig"}}[language]
        return {f"{prefix}{key}": value for key, value in source.items()}

    monkeypatch.setattr(translation, "async_get_translations", fake_get_translations)

    class Config:
        language = "de"

    class Hass:
        config = Config()

    loaded = asyncio.run(texts.async_load_texts(Hass()))
    assert loaded.get("due_soon_title", starter="Rye") == "Rye bald fällig"
    assert loaded.get("action_fed_now") == "Fed now"
    assert {call[0] for call in calls} == {"de", "en"}
    assert all(call[1:] == ("common", {"sourdough_manager"}) for call in calls)


def test_domain_matches_const():
    assert texts.DOMAIN == "sourdough_manager"
    assert '\nDOMAIN = "sourdough_manager"\n' in (COMPONENT / "const.py").read_text()


def test_strings_json_matches_en_json():
    assert _load("strings.json") == EN_FILE


def test_common_keys_are_flat_slugs():
    for key, value in EN.items():
        assert key.replace("_", "").isalnum() and key == key.lower(), key
        assert isinstance(value, str)


def test_de_has_same_keys_and_placeholders_as_en():
    en_flat = _flatten(EN_FILE)
    de_flat = _flatten(DE_FILE)
    assert set(de_flat) == set(en_flat)
    for key, value in en_flat.items():
        assert _placeholders(de_flat[key]) == _placeholders(value), key


@pytest.mark.parametrize("fr_returns_english", [False, True])
def test_async_load_texts_unknown_language_falls_back_to_english(monkeypatch, fr_returns_english):
    translation = pytest.importorskip("homeassistant.helpers.translation")
    prefix = "component.sourdough_manager.common."

    async def fake_get_translations(hass, language, category, integrations=None):
        if language == "fr" and not fr_returns_english:
            return {}
        return {f"{prefix}{key}": value for key, value in EN.items()}

    monkeypatch.setattr(translation, "async_get_translations", fake_get_translations)

    class Config:
        language = "fr"

    class Hass:
        config = Config()

    loaded = asyncio.run(texts.async_load_texts(Hass()))
    assert loaded.get("due_soon_title", starter="Rye") == "Rye feeding due soon"
    assert loaded.duration(26.5) == "1 day 2 hours 30 minutes"
    assert loaded.strings == EN
