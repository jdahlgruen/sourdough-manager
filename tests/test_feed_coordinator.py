"""Coordinator feed/archive paths, run on the real methods with fake HA parts."""
import asyncio
import importlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

sys.path.insert(0, str(Path(__file__).parents[1]))
integration = importlib.import_module("custom_components.sourdough_manager")
coordinator_module = importlib.import_module(
    "custom_components.sourdough_manager.coordinator"
)
storage_module = importlib.import_module("custom_components.sourdough_manager.storage")
SourdoughCoordinator = coordinator_module.SourdoughCoordinator
# HA may alias voluptuous to another engine; use the one the schemas use.
Invalid = integration.vol.Invalid
DOMAIN = "sourdough_manager"


class FakeArchive:
    def __init__(self, records=None):
        self.records = list(records or [])
        self.updates = 0

    async def async_load(self):
        return list(self.records)

    async def async_update(self, fn):
        self.updates += 1
        self.records = fn(list(self.records))
        return list(self.records)


class FakeStore:
    def __init__(self):
        self.saved = []

    async def save(self, data):
        self.saved.append(data)


def make_coordinator(data=None, archive=None, entry_id="e1", title="Rye"):
    coord = object.__new__(SourdoughCoordinator)
    coord.data = {
        "last_fed": None,
        "location": "bench",
        "feed_history": [],
        "selected_feed_id": None,
        "feed_edit_at": None,
        "next_flour": None,
        "next_ratio": None,
        "next_note": None,
        "archive_imported": True,
        **(data or {}),
    }
    coord.archive_fake = archive or FakeArchive()
    coord.hass = SimpleNamespace(data={DOMAIN: {"archive": coord.archive_fake}})
    coord.entry = SimpleNamespace(entry_id=entry_id, title=title, options={}, data={})
    coord.store = FakeStore()
    coord._was_due = coord._was_due_soon = False
    coord._event_listeners = []

    def set_data(new):
        coord.data = new

    async def noop():
        return None

    coord.async_set_updated_data = set_data
    coord.next_due = lambda: None
    coord._fire = lambda event_type: None
    coord._async_clear_overdue_notification = noop
    return coord


def run(coro):
    return asyncio.run(coro)


def iso(minutes_ago=0):
    return (dt_util.utcnow() - timedelta(minutes=minutes_ago)).isoformat()


def history_feed(feed_id, fed_at, **fields):
    return {
        "id": feed_id,
        "fed_at": fed_at,
        "location": "bench",
        "due_at": None,
        "minutes_after_due": None,
        **fields,
    }


def archived(feed_id, fed_at, entry_id="e1", **fields):
    return {
        "id": feed_id,
        "entry_id": entry_id,
        "starter": "Rye",
        "fed_at": fed_at,
        "location": "bench",
        "flour": None,
        "ratio": None,
        "note": None,
        **fields,
    }


# --- record_feed -----------------------------------------------------------


def test_suppressed_duplicate_does_not_add_archive_record():
    coord = make_coordinator({"last_fed": dt_util.utcnow().isoformat()})
    assert run(coord.record_feed(protect_duplicate=True)) is False
    assert coord.archive_fake.updates == 0
    assert coord.archive_fake.records == []


def test_double_press_archives_only_one_feed():
    coord = make_coordinator({"next_flour": "Roggen 1150", "next_ratio": "1:1:1"})
    assert run(coord.record_feed(protect_duplicate=True)) is True
    assert run(coord.record_feed(protect_duplicate=True)) is False
    assert len(coord.archive_fake.records) == 1
    assert len(coord.data["feed_history"]) == 1


def test_fed_now_uses_text_entity_values_and_clears_note():
    coord = make_coordinator(
        {"next_flour": "Roggen 1150", "next_ratio": "1:1:1", "next_note": "warm"}
    )
    assert run(coord.record_feed(protect_duplicate=True)) is True
    feed = coord.data["feed_history"][-1]
    assert (feed["flour"], feed["ratio"], feed["note"]) == ("Roggen 1150", "1:1:1", "warm")
    [record] = coord.archive_fake.records
    assert set(record) == {"id", "entry_id", "starter", "fed_at", "location", "flour", "ratio", "note"}
    assert record["id"] == feed["id"]
    assert (record["entry_id"], record["starter"]) == ("e1", "Rye")
    assert (record["flour"], record["ratio"], record["note"]) == ("Roggen 1150", "1:1:1", "warm")
    assert coord.data["next_flour"] == "Roggen 1150"
    assert coord.data["next_ratio"] == "1:1:1"
    assert coord.data["next_note"] is None
    assert coord.store.saved[-1] is coord.data


def test_feed_and_refrigerate_uses_text_entity_values():
    coord = make_coordinator({"next_flour": "Weizen 550", "next_ratio": "1:1:0,7"})

    async def set_location(location):
        coord.data = {**coord.data, "location": location}

    coord.set_location = set_location
    assert run(coord.record_feed_in_fridge()) is True
    [record] = coord.archive_fake.records
    assert (record["flour"], record["ratio"], record["location"]) == (
        "Weizen 550",
        "1:1:0,7",
        "refrigerator",
    )


def test_service_values_win_and_become_next_values():
    coord = make_coordinator({"next_flour": "Roggen 1150", "next_ratio": "1:1:1"})
    fed_at = datetime(2026, 12, 5, 8, tzinfo=UTC)
    assert run(coord.record_feed(fed_at, flour="Dinkel 630", ratio="", note="test"))
    [record] = coord.archive_fake.records
    assert (record["flour"], record["ratio"], record["note"]) == ("Dinkel 630", "1:1:1", "test")
    assert record["fed_at"] == fed_at.isoformat()
    assert coord.data["next_flour"] == "Dinkel 630"
    assert coord.data["next_note"] is None


# --- update_feed -----------------------------------------------------------


def test_update_feed_unknown_id_raises_feed_not_found():
    coord = make_coordinator()
    with pytest.raises(HomeAssistantError) as err:
        run(coord.update_feed("missing", flour="x"))
    assert err.value.translation_key == "feed_not_found"


def test_update_feed_archive_only_updates_archive():
    archive = FakeArchive([archived("old", "2026-01-01T08:00:00+00:00")])
    coord = make_coordinator(archive=archive)
    run(
        coord.update_feed(
            "old",
            fed_at=datetime(2026, 1, 1, 10, tzinfo=UTC),
            flour="Roggen 1150",
            ratio="1:1:1",
        )
    )
    [record] = archive.records
    assert record["fed_at"] == "2026-01-01T10:00:00+00:00"
    assert (record["flour"], record["ratio"], record["note"]) == ("Roggen 1150", "1:1:1", None)
    assert coord.data["feed_history"] == []


def test_update_feed_in_history_updates_both_and_prefills_next_values():
    fed_at = iso(60)
    archive = FakeArchive([archived("f1", fed_at)])
    coord = make_coordinator(
        {"feed_history": [history_feed("f1", fed_at)], "last_fed": fed_at},
        archive=archive,
    )
    run(coord.update_feed("f1", flour="Roggen 1150", ratio="1:1:1"))
    assert coord.data["feed_history"][0]["flour"] == "Roggen 1150"
    assert archive.records[0]["ratio"] == "1:1:1"
    assert coord.data["next_flour"] == "Roggen 1150"
    assert coord.data["next_ratio"] == "1:1:1"


def test_update_feed_fed_at_uses_upstream_correction_path():
    old = "2026-12-05T08:00:00+00:00"
    archive = FakeArchive([archived("f1", old)])
    coord = make_coordinator(
        {"feed_history": [history_feed("f1", old)], "last_fed": old}, archive=archive
    )
    new = datetime(2026, 12, 5, 9, tzinfo=UTC)
    run(coord.update_feed("f1", fed_at=new))
    assert coord.data["last_fed"] == new.isoformat()
    assert coord.data["feed_history"][0]["fed_at"] == new.isoformat()
    assert archive.records[0]["fed_at"] == new.isoformat()


def test_update_feed_empty_string_clears_field():
    archive = FakeArchive([archived("old", "2026-01-01T08:00:00+00:00", note="n")])
    coord = make_coordinator(archive=archive)
    run(coord.update_feed("old", note=""))
    assert archive.records[0]["note"] is None


# --- upstream correction and deletion --------------------------------------


def test_apply_selected_feed_edit_updates_archive_fed_at():
    old = "2026-12-05T08:00:00+00:00"
    archive = FakeArchive([archived("f1", old)])
    coord = make_coordinator(
        {
            "feed_history": [history_feed("f1", old)],
            "selected_feed_id": "f1",
            "feed_edit_at": "2026-12-05T07:30:00+00:00",
        },
        archive=archive,
    )
    run(coord.apply_selected_feed_edit())
    assert archive.records[0]["fed_at"] == "2026-12-05T07:30:00+00:00"


def test_delete_selected_feed_deletes_archive_record():
    archive = FakeArchive(
        [archived("f1", "2026-12-05T08:00:00+00:00"), archived("x", "2026-12-04T08:00:00+00:00", entry_id="e2")]
    )
    coord = make_coordinator(
        {
            "feed_history": [history_feed("f1", "2026-12-05T08:00:00+00:00")],
            "selected_feed_id": "f1",
        },
        archive=archive,
    )
    run(coord.delete_selected_feed())
    assert [record["id"] for record in archive.records] == ["x"]


# --- load / import ---------------------------------------------------------


def test_history_is_imported_once_and_flag_set():
    fed_at = "2026-12-05T08:00:00+00:00"
    coord = make_coordinator(
        {"archive_imported": False, "feed_history": [history_feed("f1", fed_at)]}
    )
    run(coord.async_load_archive())
    assert [record["id"] for record in coord.archive_fake.records] == ["f1"]
    assert coord.data["archive_imported"] is True
    assert coord.store.saved[-1]["archive_imported"] is True


def test_no_reimport_when_flag_set():
    coord = make_coordinator(
        {
            "archive_imported": True,
            "feed_history": [history_feed("f1", "2026-12-05T08:00:00+00:00")],
        }
    )
    run(coord.async_load_archive())
    assert coord.archive_fake.records == []
    assert coord.archive_fake.updates == 0


def test_load_prefills_next_values_from_latest_archive_record():
    archive = FakeArchive(
        [
            archived("a", "2026-12-04T08:00:00+00:00", flour="Alt", ratio="1:2:2"),
            archived("b", "2026-12-05T08:00:00+00:00", flour="Roggen 1150", ratio="1:1:1"),
            archived("c", "2026-12-06T08:00:00+00:00", entry_id="e2", flour="Weizen 550"),
        ]
    )
    coord = make_coordinator(archive=archive)
    run(coord.async_load_archive())
    assert coord.data["next_flour"] == "Roggen 1150"
    assert coord.data["next_ratio"] == "1:1:1"


def test_set_next_field_stores_value_and_empty_as_none():
    coord = make_coordinator()
    run(coord.set_next_field("flour", "Roggen 1150 / Dinkel 630 50:50"))
    assert coord.data["next_flour"] == "Roggen 1150 / Dinkel 630 50:50"
    run(coord.set_next_field("flour", ""))
    assert coord.data["next_flour"] is None


def test_new_store_defaults_include_next_fields():
    class EmptyStore:
        saved = None

        async def async_load(self):
            return None

        async def async_save(self, data):
            self.saved = data

    store = object.__new__(storage_module.StarterStore)
    store._store = EmptyStore()
    data = run(store.load("refrigerator", "2026-01-01T08:00:00+00:00"))
    assert data["location"] == "refrigerator"
    assert data["last_fed"] == "2026-01-01T08:00:00+00:00"
    assert data["archive_imported"] is False
    for key in ("next_flour", "next_ratio", "next_note"):
        assert data[key] is None
    assert store._store.saved == data


# --- service schemas -------------------------------------------------------


def test_record_feed_schema_with_and_without_new_fields():
    schema = integration.SERVICE_SCHEMA
    assert schema({"config_entry_id": "e1"}) == {"config_entry_id": "e1"}
    data = schema(
        {"config_entry_id": "e1", "flour": "Roggen 1150", "ratio": "1:1:1", "note": "n"}
    )
    assert data["flour"] == "Roggen 1150"
    with pytest.raises(Invalid):
        schema({"config_entry_id": "e1", "flour": "x" * 101})
    with pytest.raises(Invalid):
        schema({"config_entry_id": "e1", "note": "x" * 256})
    assert schema({"config_entry_id": "e1", "note": "x" * 255})


def test_update_feed_schema_with_and_without_new_fields():
    schema = integration.UPDATE_FEED_SCHEMA
    assert schema({"config_entry_id": "e1", "feed_id": "f1"})
    data = schema(
        {
            "config_entry_id": "e1",
            "feed_id": "f1",
            "fed_at": "2026-12-05 08:00:00",
            "flour": "Roggen 1150",
            "ratio": "1:1:1",
            "note": "",
        }
    )
    assert isinstance(data["fed_at"], datetime)
    with pytest.raises(Invalid):
        schema({"config_entry_id": "e1"})
    with pytest.raises(Invalid):
        schema({"config_entry_id": "e1", "feed_id": "f1", "ratio": "x" * 101})


# --- audit fixes -----------------------------------------------------------


class YieldingStore(FakeStore):
    """Pauses like the real Store, whose write runs in an executor."""

    async def save(self, data):
        await asyncio.sleep(0)
        self.saved.append(data)


def test_naive_fed_at_is_local_time():
    old_tz = dt_util.get_default_time_zone()
    dt_util.set_default_time_zone(dt_util.get_time_zone("Europe/Berlin"))
    try:
        coord = make_coordinator()
        run(coord.record_feed(datetime(2026, 12, 7, 8, 0)))
    finally:
        dt_util.set_default_time_zone(old_tz)
    assert coord.data["last_fed"] == "2026-12-07T07:00:00+00:00"


def test_simultaneous_fed_now_records_one_feed():
    coord = make_coordinator()
    coord.store = YieldingStore()

    async def both():
        return await asyncio.gather(
            coord.record_feed(protect_duplicate=True),
            coord.record_feed(protect_duplicate=True),
        )

    assert sorted(run(both())) == [False, True]
    assert len(coord.data["feed_history"]) == 1


def test_update_feed_keeps_a_feed_recorded_during_the_archive_write():
    coord = make_coordinator({"feed_history": [history_feed("a", iso(60))]})

    class SlowArchive(FakeArchive):
        async def async_update(self, fn):
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            return await super().async_update(fn)

    coord.archive_fake = SlowArchive([archived("a", iso(60))])
    coord.hass.data[DOMAIN]["archive"] = coord.archive_fake

    async def both():
        await asyncio.gather(
            coord.update_feed("a", note="sour"),
            coord.record_feed(),
        )

    run(both())
    history = coord.data["feed_history"]
    assert len(history) == 2
    assert history[0]["note"] == "sour"


def test_reload_does_not_refire_an_existing_overdue_state(monkeypatch):
    coord = make_coordinator()

    async def load(location, last_fed):
        return dict(coord.data)

    async def texts(hass):
        return None

    coord.store.load = load
    monkeypatch.setattr(coordinator_module, "async_load_texts", texts)
    coord._update_configuration_issue = lambda: None
    coord.schedule_state = lambda: (True, False)
    run(coord.async_load())
    assert coord._was_due is True
    assert coord._was_due_soon is False


def test_overdue_push_repeats_only_after_the_interval():
    now = dt_util.utcnow()
    coord = make_coordinator()
    coord.entry.options = {
        "notification_targets": ["notify.phone"],
        "overdue_interval_minutes": 60,
    }
    coord.next_due = lambda: now - timedelta(minutes=10)
    coord.push_notifications_paused = lambda: False
    coord.texts = SimpleNamespace(overdue_copy=lambda starter, hours: ("t", "m"))
    sent = []

    async def notify(targets, message, **kwargs):
        sent.append(targets)

    coord._async_notify = notify

    coord.data["last_overdue_reminder_at"] = (now - timedelta(minutes=5)).isoformat()
    assert run(coord._async_send_overdue_reminder()) is False
    assert sent == []

    coord.data["last_overdue_reminder_at"] = (now - timedelta(minutes=61)).isoformat()
    assert run(coord._async_send_overdue_reminder()) is True
    assert sent == [["notify.phone"]]


# --- guided input ----------------------------------------------------------


def test_next_ratio_numbers_read_and_write():
    number = importlib.import_module("custom_components.sourdough_manager.number")
    coord = make_coordinator({"next_ratio": "1:1:0,7"})
    flour = number.RatioPartNumber(coord, "next", 1)
    assert flour.native_value == 1.0
    run(flour.async_set_native_value(2.0))
    assert coord.data["next_ratio"] == "1:2:0,7"
    coord.data["next_ratio"] = "1:1:1 + Roggen"
    assert flour.native_value is None


def test_select_feed_stages_fields_from_history():
    coord = make_coordinator(
        {
            "feed_history": [
                history_feed("a", iso(60), flour="Roggen", ratio="1:1:1", note="x")
            ]
        }
    )
    run(coord.select_feed("a"))
    assert (
        coord.data["edit_flour"],
        coord.data["edit_ratio"],
        coord.data["edit_note"],
    ) == ("Roggen", "1:1:1", "x")


def test_select_feed_falls_back_to_archive_for_pre_fork_entries():
    coord = make_coordinator(
        {"feed_history": [history_feed("a", iso(60))]},
        archive=FakeArchive([archived("a", iso(60), flour="Weizen", ratio="1:2:2")]),
    )
    run(coord.select_feed("a"))
    assert coord.data["edit_flour"] == "Weizen"
    assert coord.data["edit_ratio"] == "1:2:2"


def test_delete_stages_fields_of_new_selection():
    coord = make_coordinator(
        {
            "feed_history": [
                history_feed("a", iso(120), flour="Alt"),
                history_feed("b", iso(60), flour="Neu"),
            ],
            "selected_feed_id": "b",
        }
    )
    run(coord.delete_selected_feed())
    assert coord.data["selected_feed_id"] == "a"
    assert coord.data["edit_flour"] == "Alt"


def test_record_feed_stages_new_feed_fields():
    coord = make_coordinator({"next_flour": "Roggen", "next_ratio": "1:1:1"})
    run(coord.record_feed())
    assert coord.data["edit_flour"] == "Roggen"
    assert coord.data["edit_ratio"] == "1:1:1"


def test_load_stages_fields_of_selected_feed():
    coord = make_coordinator(
        {
            "feed_history": [history_feed("a", iso(60), flour="Roggen")],
            "selected_feed_id": "a",
        }
    )
    run(coord.async_load_archive())
    assert coord.data["edit_flour"] == "Roggen"


def test_edit_text_sets_only_edit_state():
    coord = make_coordinator(
        {
            "feed_history": [history_feed("a", iso(60), flour="Roggen")],
            "selected_feed_id": "a",
        }
    )
    run(coord.set_edit_field("flour", "Dinkel"))
    assert coord.data["edit_flour"] == "Dinkel"
    assert coord.data["feed_history"][0]["flour"] == "Roggen"


def test_edit_entities_need_a_selected_feed():
    number = importlib.import_module("custom_components.sourdough_manager.number")
    text = importlib.import_module("custom_components.sourdough_manager.text")
    coord = make_coordinator({"edit_ratio": "1:2:2"})
    part = number.RatioPartNumber(coord, "edit", 2)
    flour = text.EditFeedFieldText(coord, "flour", 100)
    coord.last_update_success = True
    assert part.native_value == 2.0
    assert not part.available and not flour.available
    coord.data["feed_history"] = [history_feed("a", iso(60))]
    coord.data["selected_feed_id"] = "a"
    assert part.available and flour.available


def test_correction_changes_fields_without_new_entry_or_reset():
    until = iso(-30)
    coord = make_coordinator(
        {
            "feed_history": [
                history_feed("a", iso(60), flour="Roggen", ratio="1:1:1", note=None)
            ],
            "selected_feed_id": "a",
            "snoozed_until": until,
        },
        archive=FakeArchive([archived("a", iso(60), flour="Roggen", ratio="1:1:1")]),
    )
    coord.data["feed_edit_at"] = coord.data["feed_history"][0]["fed_at"]
    coord.data.update(edit_flour="Roggen 1150", edit_ratio="1:2:1,4", edit_note="steif")
    run(coord.apply_feed_correction())
    feed = coord.data["feed_history"][0]
    assert len(coord.data["feed_history"]) == 1
    assert (feed["flour"], feed["ratio"], feed["note"]) == (
        "Roggen 1150",
        "1:2:1,4",
        "steif",
    )
    assert coord.archive_fake.records[0]["ratio"] == "1:2:1,4"
    assert coord.data["snoozed_until"] == until


def test_correction_with_new_time_uses_time_path():
    parse = coordinator_module.parse_datetime
    new_time = iso(30)
    coord = make_coordinator(
        {
            "feed_history": [history_feed("a", iso(60), flour="Roggen")],
            "selected_feed_id": "a",
            "feed_edit_at": new_time,
            "snoozed_until": iso(-30),
            "edit_flour": "Roggen",
        },
        archive=FakeArchive([archived("a", iso(60), flour="Roggen")]),
    )
    run(coord.apply_feed_correction())
    assert len(coord.data["feed_history"]) == 1
    assert parse(coord.data["feed_history"][0]["fed_at"]) == parse(new_time)
    assert parse(coord.archive_fake.records[0]["fed_at"]) == parse(new_time)
    assert coord.data["snoozed_until"] is None
    assert coord.data["feed_history"][0]["flour"] == "Roggen"


def test_correction_without_selection_raises():
    coord = make_coordinator()
    with pytest.raises(HomeAssistantError):
        run(coord.apply_feed_correction())


def test_feed_selector_shows_flour_and_ratio_and_stays_unique():
    select = importlib.import_module("custom_components.sourdough_manager.select")
    same_minute = "2026-12-09T16:00:00+00:00"
    coord = make_coordinator(
        {
            "feed_history": [
                history_feed("aaaaaa1", same_minute, flour="Roggen", ratio="1:1:1"),
                history_feed("bbbbbb2", same_minute, flour="Roggen", ratio="1:1:1"),
            ]
        }
    )
    coord.texts = SimpleNamespace(feed_option_label=lambda local, loc: "09.12. 17:00")
    options = select.FeedToEditSelect(coord).options
    assert len(set(options)) == 2
    assert all(o.startswith("09.12. 17:00 · Roggen · 1:1:1") for o in options)


def test_feed_selector_uses_archive_for_pre_fork_entries():
    select = importlib.import_module("custom_components.sourdough_manager.select")
    coord = make_coordinator(
        {"feed_history": [history_feed("a", iso(60))]},
        archive=FakeArchive([archived("a", iso(60), flour="Weizen", ratio="1:2:2")]),
    )
    coord.texts = SimpleNamespace(feed_option_label=lambda local, loc: "Mo")
    assert select.FeedToEditSelect(coord).options == ["Mo · Weizen · 1:2:2"]


def test_update_feed_service_refreshes_staged_fields_of_selected_feed():
    coord = make_coordinator(
        {
            "feed_history": [history_feed("a", iso(60), flour="Roggen", note="alt")],
            "selected_feed_id": "a",
        },
        archive=FakeArchive([archived("a", iso(60), flour="Roggen", note="alt")]),
    )
    run(coord.select_feed("a"))
    run(coord.update_feed("a", note="neu"))
    assert coord.data["edit_note"] == "neu"
    run(coord.apply_feed_correction())
    assert coord.data["feed_history"][0]["note"] == "neu"


def test_same_minute_correction_keeps_snooze():
    fed_at = "2026-12-09T16:00:42+00:00"
    until = iso(-30)
    coord = make_coordinator(
        {
            "feed_history": [history_feed("a", fed_at, flour="Roggen")],
            "selected_feed_id": "a",
            "feed_edit_at": "2026-12-09T16:00:00+00:00",
            "edit_flour": "Roggen",
            "snoozed_until": until,
        },
        archive=FakeArchive([archived("a", fed_at, flour="Roggen")]),
    )
    run(coord.apply_feed_correction())
    assert coord.data["snoozed_until"] == until
    assert coord.data["feed_history"][0]["fed_at"] == fed_at
