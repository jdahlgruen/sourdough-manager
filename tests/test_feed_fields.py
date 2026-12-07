"""Tests for flour, ratio and note resolution per feed (pure archive helpers)."""
import importlib.util
import sys
from pathlib import Path

COMPONENT = Path(__file__).parents[1] / "custom_components/sourdough_manager"

spec = importlib.util.spec_from_file_location(
    "sourdough_archive_fields", COMPONENT / "archive.py"
)
archive = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = archive
spec.loader.exec_module(archive)

resolve_feed_fields = archive.resolve_feed_fields
prefill_next = archive.prefill_next
archive_record = archive.archive_record

NEXT = {"flour": "Roggen 1150", "ratio": "1:1:1", "note": None}


def test_given_values_win():
    assert resolve_feed_fields({"flour": "Dinkel 630"}, NEXT) == {
        "flour": "Dinkel 630",
        "ratio": "1:1:1",
        "note": None,
    }


def test_empty_string_falls_back():
    assert resolve_feed_fields({"flour": ""}, NEXT)["flour"] == "Roggen 1150"


def test_whitespace_only_falls_back():
    assert resolve_feed_fields({"ratio": "   "}, NEXT)["ratio"] == "1:1:1"


def test_none_falls_back():
    assert resolve_feed_fields({"flour": None, "note": "warm"}, NEXT) == {
        "flour": "Roggen 1150",
        "ratio": "1:1:1",
        "note": "warm",
    }


def test_first_feed_all_none():
    assert resolve_feed_fields({}, {"flour": None, "ratio": None, "note": None}) == {
        "flour": None,
        "ratio": None,
        "note": None,
    }


def test_empty_next_value_becomes_none():
    assert resolve_feed_fields({}, {"flour": "", "ratio": None, "note": None})["flour"] is None


def test_prefill_next_fills_only_empty_values():
    latest = {"flour": "Weizen 550", "ratio": "1:1:0,7", "note": "x"}
    assert prefill_next({"flour": None, "ratio": "1:2:2"}, latest) == {
        "flour": "Weizen 550",
        "ratio": "1:2:2",
    }


def test_prefill_next_without_latest_is_unchanged():
    assert prefill_next({"flour": None, "ratio": None}, None) == {
        "flour": None,
        "ratio": None,
    }


def test_prefill_next_never_touches_note():
    assert "note" not in prefill_next({"flour": None, "ratio": None}, {"note": "n"})


def test_archive_record_has_exact_keys():
    feed = {
        "id": "abc",
        "fed_at": "2026-12-05T08:00:00+00:00",
        "location": "bench",
        "due_at": None,
        "minutes_after_due": None,
        "flour": "Roggen 1150",
        "ratio": "1:1:1",
        "note": None,
    }
    assert archive_record("e1", "Rye", feed) == {
        "id": "abc",
        "entry_id": "e1",
        "starter": "Rye",
        "fed_at": "2026-12-05T08:00:00+00:00",
        "location": "bench",
        "flour": "Roggen 1150",
        "ratio": "1:1:1",
        "note": None,
    }
