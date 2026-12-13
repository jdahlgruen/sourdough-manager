"""Tests for the persistent feed archive pure functions."""
import importlib.util
import sys
from pathlib import Path

import pytest

COMPONENT = Path(__file__).parents[1] / "custom_components/sourdough_manager"

spec = importlib.util.spec_from_file_location(
    "sourdough_archive", COMPONENT / "archive.py"
)
archive = importlib.util.module_from_spec(spec)
assert spec.loader is not None
sys.modules[spec.name] = archive
spec.loader.exec_module(archive)

add_record = archive.add_record
update_record = archive.update_record
delete_record = archive.delete_record
import_history = archive.import_history
latest_for = archive.latest_for
sorted_newest_first = archive.sorted_newest_first


def rec(id_, entry="e1", fed_at="2026-01-01T08:00:00+00:00", **kw):
    return {
        "id": id_,
        "entry_id": entry,
        "starter": "Rye",
        "fed_at": fed_at,
        "location": "bench",
        "flour": None,
        "ratio": None,
        "note": None,
        **kw,
    }


REC = rec("a")
HIST2 = [
    {"id": "h1", "fed_at": "2026-01-01T08:00:00+00:00", "location": "bench",
     "due_at": None, "minutes_after_due": 0},
    {"id": "h2", "fed_at": "2026-01-03T08:00:00+00:00", "location": "refrigerator",
     "due_at": None, "minutes_after_due": 5},
]


def test_add_is_idempotent():
    r = add_record([], REC)
    assert add_record(r, REC) == r


def test_add_replaces_same_id():
    r = add_record([REC], {**REC, "note": "x"})
    assert r == [{**REC, "note": "x"}]


def test_update_unknown_raises():
    with pytest.raises(ValueError):
        update_record([], "x", flour="Dinkel")


def test_update_changes_only_given_fields():
    assert update_record([REC], "a", note="ok")[0] == {**REC, "note": "ok"}


def test_delete_unknown_unchanged():
    assert delete_record([REC], "zzz") == [REC]


def test_delete_known():
    assert delete_record([REC, rec("b")], "a") == [rec("b")]


def test_import_history_once():
    r = import_history([], "e1", "Rye", HIST2)
    assert len(r) == 2
    assert import_history(r, "e1", "Rye", HIST2) == r


def test_import_history_shape():
    r = import_history([], "e1", "Rye", HIST2)
    assert r[1] == {
        "id": "h2",
        "entry_id": "e1",
        "starter": "Rye",
        "fed_at": "2026-01-03T08:00:00+00:00",
        "location": "refrigerator",
        "flour": None,
        "ratio": None,
        "note": None,
    }


def test_records_survive_other_entry():
    r = import_history([rec("a")], "e2", "Neu", HIST2[:1])
    assert {x["entry_id"] for x in r} == {"e1", "e2"}


def test_sorted_newest_first():
    old = rec("o", fed_at="2026-01-01T08:00:00+00:00")
    new = rec("n", fed_at="2026-02-01T08:00:00+00:00")
    assert [x["id"] for x in sorted_newest_first([old, new])] == ["n", "o"]


def test_mixed_offsets_sort_by_instant():
    # 09:00+02:00 is 07:00 UTC, i.e. older than 08:00+00:00 despite sorting later as text.
    utc = rec("utc", fed_at="2026-01-01T08:00:00+00:00")
    berlin = rec("berlin", fed_at="2026-01-01T09:00:00+02:00")
    broken = rec("broken", fed_at="not a date")
    missing = rec("missing", fed_at=None)
    ordered = sorted_newest_first([berlin, broken, utc, missing])
    assert [x["id"] for x in ordered[:2]] == ["utc", "berlin"]
    assert {x["id"] for x in ordered[2:]} == {"broken", "missing"}
    assert latest_for([berlin, utc], "e1") == utc


def test_fed_at_stored_as_utc():
    feed = {"id": "f", "fed_at": "2026-01-01T09:00:00+02:00", "location": "bench"}
    assert archive.archive_record("e1", "Rye", feed)["fed_at"] == "2026-01-01T07:00:00+00:00"
    [imported] = import_history([], "e1", "Rye", [feed])
    assert imported["fed_at"] == "2026-01-01T07:00:00+00:00"
    [changed] = update_record([rec("a")], "a", fed_at="2026-01-02T10:30:00+01:00")
    assert changed["fed_at"] == "2026-01-02T09:30:00+00:00"
    assert archive.utc_iso("garbage") == "garbage"
    assert archive.utc_iso(None) is None
    assert archive.utc_iso("2026-01-01T09:00:00") == "2026-01-01T09:00:00"


def test_latest_for():
    old = rec("o", fed_at="2026-01-01T08:00:00+00:00")
    new = rec("n", fed_at="2026-02-01T08:00:00+00:00")
    other = rec("x", entry="e2", fed_at="2026-03-01T08:00:00+00:00")
    assert latest_for([old, new, other], "e1") == new
    assert latest_for([old], "nope") is None


def test_inputs_not_mutated():
    base = [rec("a"), rec("b", fed_at="2026-02-01T08:00:00+00:00")]
    snapshot = [dict(x) for x in base]
    add_record(base, rec("c"))
    update_record(base, "a", note="n")
    delete_record(base, "a")
    import_history(base, "e9", "S", HIST2)
    sorted_newest_first(base)
    assert base == snapshot
    assert add_record(base, rec("c")) is not base


def test_parse_ratio():
    assert archive.parse_ratio("1:1:0,7") == (1.0, 1.0, 0.7)
    assert archive.parse_ratio(" 1 : 2 : 1.4 ") == (1.0, 2.0, 1.4)
    for bad in (None, "", "1:1", "1:1:1 + Roggen", "a:b:c"):
        assert archive.parse_ratio(bad) is None


def test_format_ratio():
    assert archive.format_ratio((1.0, 2.0, 1.4)) == "1:2:1,4"
    assert archive.format_ratio((1.0, 1.0, 0.7)) == "1:1:0,7"
    assert archive.format_ratio((10.0, 0.25, 1.0)) == "10:0,2:1"


def test_with_ratio_part():
    assert archive.with_ratio_part("1:1:0,7", 1, 2) == "1:2:0,7"
    assert archive.with_ratio_part(None, 2, 0.7) == "1:1:0,7"
    assert archive.with_ratio_part("1:1:1 + Roggen", 0, 2) == "2:1:1"


def test_feed_label_suffix():
    assert (
        archive.feed_label_suffix({"flour": "Roggen 1150", "ratio": "1:1:1"})
        == " · Roggen 1150 · 1:1:1"
    )
    assert archive.feed_label_suffix({"flour": None, "ratio": "1:2:2"}) == " · 1:2:2"
    assert archive.feed_label_suffix({}) == ""
