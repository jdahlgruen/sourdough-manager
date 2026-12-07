"""ArchiveStore: writer lock and the update signal the archive sensors rely on."""
import asyncio
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
archive = importlib.import_module("custom_components.sourdough_manager.archive")
const = importlib.import_module("custom_components.sourdough_manager.const")


class FakeStore:
    def __init__(self, hass, version, key):
        self.data = None

    async def async_load(self):
        await asyncio.sleep(0)  # yield, so an unlocked writer would interleave
        return self.data

    async def async_save(self, data):
        await asyncio.sleep(0)
        self.data = data


def make_store(monkeypatch):
    signals = []
    monkeypatch.setattr("homeassistant.helpers.storage.Store", FakeStore)
    monkeypatch.setattr(
        "homeassistant.helpers.dispatcher.async_dispatcher_send",
        lambda hass, signal: signals.append(signal),
    )
    return archive.ArchiveStore(object()), signals


def test_update_saves_records_and_signals_once(monkeypatch):
    store, signals = make_store(monkeypatch)

    records = asyncio.run(store.async_update(lambda r: [*r, {"id": "a"}]))

    assert records == [{"id": "a"}]
    assert store.records == [{"id": "a"}]
    assert store._store.data == {"feeds": [{"id": "a"}]}
    assert signals == [const.SIGNAL_ARCHIVE_UPDATED]


def test_concurrent_updates_keep_both_records(monkeypatch):
    store, signals = make_store(monkeypatch)

    async def both():
        await asyncio.gather(
            store.async_update(lambda r: [*r, {"id": "a"}]),
            store.async_update(lambda r: [*r, {"id": "b"}]),
        )

    asyncio.run(both())

    assert sorted(item["id"] for item in store.records) == ["a", "b"]
    assert len(signals) == 2
