# Geführte Eingabe Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Verhältnis über drei Zahlen eingeben und vorhandene Fütterungen (Zeit, Mehl, Verhältnis, Notiz) im Dashboard bearbeiten, ohne neue Einträge anzulegen.

**Architecture:** Das Verhältnis bleibt Text (`1:2:1,4`); `number`-Entitäten lesen/schreiben ihn über reine Hilfsfunktionen in `archive.py`. Ein Bearbeiten-Zustand (`edit_flour|edit_ratio|edit_note`) im Starter-Speicher wird bei jeder Auswahl aus dem Eintrag befüllt; ein neuer Coordinator-Schritt `apply_feed_correction` nutzt den vorhandenen Zeit-Korrekturweg nur bei geänderter Zeit und für die Felder `update_feed`.

**Tech Stack:** Home Assistant Custom Integration (Python 3.13/3.14), pytest, ruff; Dashboard per Python-Generator im Homelab-Repo.

**Spec:** `docs/superpowers/specs/2026-12-12-gefuehrte-eingabe-design.md`

## Global Constraints

- Ziel-Version `1.14.0-jd.3`; Tag `v1.14.0-jd.3` auf `jd/main` (Release-Workflow prüft Tag = `manifest.json`).
- Archivformat unverändert: `ratio` bleibt Text. Keine Migration bestehender Daten außer neuen Schlüsseln mit `None`.
- `SCHEMA_VERSION` bleibt 8.
- Verhältnis-Zahlen: Bereich 0–50, Schritt 0,1, Modus `box`; Ausgabe mit Dezimalkomma, ohne überflüssige Nullen, Trenner `:`; fehlende Teile = 1.
- Upstream-Dateien nur minimal ändern; neue Logik in `archive.py`, `feed_archive.py`, neuer `number.py`.
- `strings.json` muss gleich `translations/en.json` sein (Test `test_strings_json_matches_en_json`).
- Tests: `.venv/bin/python -m pytest -q`, Lint: `.venv/bin/python -m ruff check .` — beide grün vor jedem Commit.
- Commit-Nachrichten enden mit `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Freitext-Verhältnis (`1:1:1 + Roggen`, `1:1`) im Eintrag → Zahlen-Entitäten „unbekannt“, Text bleibt unverändert, bis der User eine Zahl setzt (dann `1:1:1`-Ergänzung). Test in Task 1.
2. Korrektur ohne Zeitänderung bei aktivem Schlummern → `snoozed_until` bleibt. Test in Task 4.
3. Eintrag vor dem Fork (ohne `flour`/`ratio`/`note`-Schlüssel im Verlauf) → `edit_*` aus dem Archiv. Test in Task 3.
4. Löschen des ausgewählten Eintrags → `edit_*` zeigen den neu ausgewählten Eintrag, nicht den gelöschten. Test in Task 3.
5. Zwei Einträge mit gleicher Minute → Auswahlliste bleibt eindeutig (vorhandener ID-Suffix). Test in Task 5.

---

### Task 1: Verhältnis parsen und formatieren (rein)

**Files:**
- Modify: `custom_components/sourdough_manager/archive.py`
- Test: `tests/test_archive.py`

**Interfaces:**
- Produces:
  - `parse_ratio(value: str | None) -> tuple[float, float, float] | None`
  - `format_ratio(parts: tuple[float, float, float]) -> str`
  - `with_ratio_part(value: str | None, index: int, part: float) -> str`
  - `feed_label_suffix(feed: dict) -> str`

- [ ] **Step 1: Failing tests**

```python
def test_parse_ratio():
    assert archive.parse_ratio("1:1:0,7") == (1.0, 1.0, 0.7)
    assert archive.parse_ratio(" 1 : 2 : 1.4 ") == (1.0, 2.0, 1.4)
    for bad in (None, "", "1:1", "1:1:1 + Roggen", "a:b:c"):
        assert archive.parse_ratio(bad) is None

def test_format_ratio():
    assert archive.format_ratio((1.0, 2.0, 1.4)) == "1:2:1,4"
    assert archive.format_ratio((1.0, 1.0, 0.7)) == "1:1:0,7"
    assert archive.format_ratio((10.0, 0.25, 1.0)) == "10:0,2:1"  # eine Nachkommastelle

def test_with_ratio_part():
    assert archive.with_ratio_part("1:1:0,7", 1, 2) == "1:2:0,7"
    assert archive.with_ratio_part(None, 2, 0.7) == "1:1:0,7"
    assert archive.with_ratio_part("1:1:1 + Roggen", 0, 2) == "2:1:1"

def test_feed_label_suffix():
    assert archive.feed_label_suffix({"flour": "Roggen 1150", "ratio": "1:1:1"}) == " · Roggen 1150 · 1:1:1"
    assert archive.feed_label_suffix({"flour": None, "ratio": "1:2:2"}) == " · 1:2:2"
    assert archive.feed_label_suffix({}) == ""
```

- [ ] **Step 2:** `.venv/bin/python -m pytest -q tests/test_archive.py` → FAIL (`AttributeError`).
- [ ] **Step 3: Implement** in `archive.py`. Rundung über `round(v, 1)`, Ausgabe `f"{round(v, 1):g}".replace(".", ",")`. `feed_label_suffix` nutzt `_blank`.
- [ ] **Step 4:** Tests grün, ruff grün.
- [ ] **Step 5: Commit** `feat: ratio helpers for number input and feed labels`

### Task 2: Zahlen-Entitäten für die nächste Fütterung

**Files:**
- Create: `custom_components/sourdough_manager/number.py`
- Modify: `const.py` (`Platform.NUMBER` in `PLATFORMS`), `strings.json`, `translations/en.json`, `translations/de.json`
- Test: `tests/test_feed_coordinator.py`

**Interfaces:**
- Consumes: `parse_ratio`, `with_ratio_part` (Task 1); `coordinator.set_next_field(field, value)` (vorhanden, `feed_archive.py`).
- Produces: `class RatioPartNumber(StarterEntity, NumberEntity)` mit `__init__(self, coordinator, target: Literal["next", "edit"], index: int)`; Keys/Übersetzungsschlüssel `f"{target}_ratio_{('starter','flour','water')[index]}"`; Setter ruft für `"next"` `set_next_field("ratio", …)`, für `"edit"` `set_edit_field("ratio", …)` (Task 3). `async_setup_entry` legt in dieser Task nur die drei `next`-Entitäten an.

- [ ] **Step 1: Failing test**

```python
def test_next_ratio_numbers_read_and_write():
    number = importlib.import_module("custom_components.sourdough_manager.number")
    coord = make_coordinator({"next_ratio": "1:1:0,7"})
    flour = number.RatioPartNumber(coord, "next", 1)
    assert flour.native_value == 1.0
    run(flour.async_set_native_value(2.0))
    assert coord.data["next_ratio"] == "1:2:0,7"
    coord.data["next_ratio"] = "1:1:1 + Roggen"
    assert flour.native_value is None
```

- [ ] **Step 2:** Test → FAIL (`ModuleNotFoundError`).
- [ ] **Step 3: Implement** `number.py`: `native_min_value=0`, `native_max_value=50`, `native_step=0.1`, `mode=NumberMode.BOX`, `entity_category=None` (Hauptbereich). Übersetzungen `entity.number`: EN `next_ratio_starter` „Starter share“, `next_ratio_flour` „Flour share“, `next_ratio_water` „Water share“; DE „Anteil Anstellgut“, „Anteil Mehl“, „Anteil Wasser“. `strings.json` = `en.json`.
- [ ] **Step 4:** Alle Tests + ruff grün.
- [ ] **Step 5: Commit** `feat: number inputs for the next feed's ratio`

### Task 3: Bearbeiten-Zustand und Eingabefelder

**Files:**
- Modify: `models.py` (`migrate_storage`: Schlüssel `edit_flour`, `edit_ratio`, `edit_note` = `old.get(...)`), `feed_archive.py`, `coordinator.py` (`select_feed`, `record_feed`, `delete_selected_feed`), `text.py`, `number.py`, Übersetzungen
- Test: `tests/test_feed_coordinator.py`, `tests/test_models.py` (Fixture um die drei Schlüssel ergänzen)

**Interfaces:**
- Produces (in `FeedArchiveMixin`):
  - `EDIT_KEYS: dict[str, str] = {field: f"edit_{field}" for field in FEED_FIELDS}`
  - `edit_fields_for(self, feed_id: str | None, history: list[dict]) -> dict[str, str | None]` — Schlüssel `edit_flour|edit_ratio|edit_note`; Wert je Feld aus dem Verlaufseintrag, wenn der Schlüssel dort vorhanden ist, sonst aus `self.archive.records` (gleiche ID), sonst `None`; `feed_id` `None`/unbekannt → alle `None`.
  - `async set_edit_field(self, field: FeedField, value: str) -> None` — wie `set_next_field`, Schlüssel `EDIT_KEYS`.
  - `async_load_archive` setzt zusätzlich `edit_fields_for(data["selected_feed_id"], data["feed_history"])`.
- Coordinator-Hooks: `select_feed`, `record_feed` (neuer Eintrag), `delete_selected_feed` (neu ausgewählter Eintrag) mischen `**self.edit_fields_for(<id>, <neue history>)` in ihr `data`.
- Entitäten: `EditFeedFieldText(coordinator, field, max_length)` in `text.py` für `flour`, `note` (Key `edit_flour`, `edit_note`; verfügbar nur bei `selected_feed() is not None`; Setter `set_edit_field`); in `number.py` die drei `RatioPartNumber(coord, "edit", i)` (gleiche Verfügbarkeit).
- Übersetzungen: EN „Flour (correction)“, „Note (correction)“, „Starter share (correction)“, „Flour share (correction)“, „Water share (correction)“; DE „Mehlsorte (Korrektur)“, „Notiz (Korrektur)“, „Anteil Anstellgut (Korrektur)“, „Anteil Mehl (Korrektur)“, „Anteil Wasser (Korrektur)“.

- [ ] **Step 1: Failing tests**

```python
def test_select_feed_stages_fields_from_history():
    coord = make_coordinator({"feed_history": [history_feed("a", iso(60), flour="Roggen", ratio="1:1:1", note="x")]})
    run(coord.select_feed("a"))
    assert (coord.data["edit_flour"], coord.data["edit_ratio"], coord.data["edit_note"]) == ("Roggen", "1:1:1", "x")

def test_select_feed_falls_back_to_archive_for_pre_fork_entries():
    coord = make_coordinator({"feed_history": [history_feed("a", iso(60))]},
                             archive=FakeArchive([archived("a", iso(60), flour="Weizen", ratio="1:2:2")]))
    run(coord.select_feed("a"))
    assert coord.data["edit_flour"] == "Weizen" and coord.data["edit_ratio"] == "1:2:2"
```
(`history_feed` bekommt keine Feldschlüssel, wenn keine übergeben werden — vorhandene Hilfsfunktion prüfen und ggf. so anpassen, dass ohne `**fields` die Schlüssel fehlen.)

```python
def test_delete_stages_fields_of_new_selection():
    coord = make_coordinator({"feed_history": [history_feed("a", iso(120), flour="Alt"), history_feed("b", iso(60), flour="Neu")],
                              "selected_feed_id": "b"})
    run(coord.delete_selected_feed())
    assert coord.data["selected_feed_id"] == "a" and coord.data["edit_flour"] == "Alt"

def test_record_feed_stages_new_feed_fields():
    coord = make_coordinator({"next_flour": "Roggen", "next_ratio": "1:1:1"})
    run(coord.record_feed())
    assert coord.data["edit_flour"] == "Roggen" and coord.data["edit_ratio"] == "1:1:1"

def test_edit_text_sets_only_edit_state():
    coord = make_coordinator({"feed_history": [history_feed("a", iso(60), flour="Roggen")], "selected_feed_id": "a"})
    run(coord.set_edit_field("flour", "Dinkel"))
    assert coord.data["edit_flour"] == "Dinkel"
    assert coord.data["feed_history"][0]["flour"] == "Roggen"
```
`make_coordinator` braucht für `delete_selected_feed`/`record_feed` ggf. noch Platzhalter (`option`, `_was_due`), wie bestehende Tests.

- [ ] **Step 2:** Tests → FAIL.
- [ ] **Step 3: Implement** wie in Interfaces. `test_models.py`-Fixture um `edit_*: None` ergänzen.
- [ ] **Step 4:** Alle Tests + ruff grün.
- [ ] **Step 5: Commit** `feat: staged correction fields for the selected feed`

### Task 4: Korrektur übernehmen schreibt Zeit und Felder

**Files:**
- Modify: `feed_archive.py`, `button.py` (`ApplyFeedCorrectionButton.async_press` ruft `apply_feed_correction`)
- Test: `tests/test_feed_coordinator.py`

**Interfaces:**
- Consumes: `apply_selected_feed_edit()` (coordinator, vorhanden), `update_feed(feed_id, *, flour, ratio, note)` (vorhanden; `""` leert ein Feld), `parse_datetime` (models).
- Produces: `async apply_feed_correction(self) -> None` in `FeedArchiveMixin`:
  1. kein ausgewählter Eintrag → `HomeAssistantError(translation_domain=DOMAIN, translation_key="select_feed_and_time")`;
  2. wenn `parse_datetime(data["feed_edit_at"]) != parse_datetime(selected["fed_at"])` → `await self.apply_selected_feed_edit()`;
  3. `await self.update_feed(id, flour=edit_flour or "", ratio=edit_ratio or "", note=edit_note or "")`.

- [ ] **Step 1: Failing tests**

```python
def test_correction_changes_fields_without_new_entry_or_reset():
    until = iso(-30)  # Schlummern bis in 30 min
    coord = make_coordinator({"feed_history": [history_feed("a", iso(60), flour="Roggen", ratio="1:1:1", note=None)],
                              "selected_feed_id": "a", "feed_edit_at": None, "snoozed_until": until},
                             archive=FakeArchive([archived("a", iso(60), flour="Roggen", ratio="1:1:1")]))
    coord.data["feed_edit_at"] = coord.data["feed_history"][0]["fed_at"]
    coord.data.update(edit_flour="Roggen 1150", edit_ratio="1:2:1,4", edit_note="steif")
    run(coord.apply_feed_correction())
    feed = coord.data["feed_history"][0]
    assert len(coord.data["feed_history"]) == 1
    assert (feed["flour"], feed["ratio"], feed["note"]) == ("Roggen 1150", "1:2:1,4", "steif")
    assert coord.archive_fake.records[0]["ratio"] == "1:2:1,4"
    assert coord.data["snoozed_until"] == until

def test_correction_with_new_time_uses_time_path():
    new_time = iso(30)
    coord = make_coordinator({"feed_history": [history_feed("a", iso(60), flour="Roggen")],
                              "selected_feed_id": "a", "feed_edit_at": new_time,
                              "snoozed_until": iso(-30), "edit_flour": "Roggen"},
                             archive=FakeArchive([archived("a", iso(60), flour="Roggen")]))
    run(coord.apply_feed_correction())
    assert len(coord.data["feed_history"]) == 1
    assert parse(coord.data["feed_history"][0]["fed_at"]) == parse(new_time)
    assert parse(coord.archive_fake.records[0]["fed_at"]) == parse(new_time)
    assert coord.data["snoozed_until"] is None
```
(`parse` = `models.parse_datetime`; `apply_selected_feed_edit` braucht im Fake ggf. `_was_due`-Attribute, die `make_coordinator` schon setzt.)

- [ ] **Step 2:** Tests → FAIL.
- [ ] **Step 3: Implement** `apply_feed_correction`, Button umstellen.
- [ ] **Step 4:** Alle Tests + ruff grün.
- [ ] **Step 5: Commit** `feat: apply correction writes time and fields to the same feed`

### Task 5: Auswahlliste zeigt Mehl und Verhältnis

**Files:**
- Modify: `select.py` (`FeedToEditSelect._option_map`)
- Test: `tests/test_feed_coordinator.py`

**Interfaces:**
- Consumes: `feed_label_suffix` (Task 1).
- Produces: Label = `texts.feed_option_label(...) + feed_label_suffix(item)`; Duplikat-Suffix wie bisher danach.

- [ ] **Step 1: Failing test** — `FeedToEditSelect(coord)` mit `coord.texts = SimpleNamespace(feed_option_label=lambda local, loc: "09.12. 17:00")`, zwei Einträge gleicher Minute (`flour="Roggen", ratio="1:1:1"` beide): `options` hat zwei verschiedene Labels, beide beginnen mit `"09.12. 17:00 · Roggen · 1:1:1"`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** grün.
- [ ] **Step 5: Commit** `feat: feed selector shows flour and ratio`

### Task 6: Release 1.14.0-jd.3

**Files:** `custom_components/sourdough_manager/manifest.json`, `CHANGELOG.md`

- [ ] **Step 1:** `manifest.json` `"version": "1.14.0-jd.3"`; `CHANGELOG.md` neuer Abschnitt `## 1.14.0-jd.3 (Fork)` oben: Zahlen-Eingabe Verhältnis, Bearbeiten von Zeit/Mehl/Verhältnis/Notiz über Auswahl + „Korrektur übernehmen“ (ändert denselben Eintrag; Zeitplan nur bei Zeitänderung neu), Auswahlliste mit Mehl/Verhältnis, neue Entitäten.
- [ ] **Step 2:** `SOURDOUGH_POLICY_REPOSITORY=jdahlgruen/sourdough-manager .venv/bin/python scripts/check_repository_policy.py` → „Repository policy passed“; pytest + ruff grün.
- [ ] **Step 3:** Commit `release: 1.14.0-jd.3`, `git tag v1.14.0-jd.3`, `git push origin jd/main v1.14.0-jd.3` (Host `github.com:22`).
- [ ] **Step 4:** `gh run list --workflow=release.yml --limit 1` bis `completed success`; `gh release view v1.14.0-jd.3`.
- [ ] **Step 5:** User bitten, im Marketplace auf v1.14.0-jd.3 zu aktualisieren und HA neu zu starten. Warten.

### Task 7: Dashboard (Homelab) und Einspielen

Nur mit Freigabe des Users: Schreiben ins Homelab-Repo und Änderungen auf HAOS.

**Files:**
- Create: `~/Entwicklung/Homelab/services/homeassistant/hews.py` (Websocket-Client, eine Nachricht je Aufruf, Token `SUPERVISOR_TOKEN`, Ziel `ws://supervisor/core/websocket`; Bibliothek: was im SSH-Add-on importierbar ist — vorher `ssh haos python3 -c "import websockets"` bzw. `aiohttp` prüfen)
- Modify: `~/Entwicklung/Homelab/services/homeassistant/sourdough_manager/dashboard.py`, `services/homeassistant/bestand.md` (Eintrag 2026-12-12)

- [ ] **Step 1:** Freigabe einholen (hews.py nach `/root/hews.py`, HA-Git-Sicherung, Dashboard speichern, Homelab-Dateien).
- [ ] **Step 2:** `hews.py` anlegen, kopieren, Test: `{"type":"get_states"}` liefert Liste.
- [ ] **Step 3:** Entity-IDs der neuen Entitäten je Starter aus `get_states` ermitteln (Suche nach `unique_id`-Muster über `config/entity_registry/list`, Keys `next_ratio_*`, `edit_*`, `feed_to_edit`, `last_fed_date`, `last_fed_clock`, `apply_feed_correction`, `delete_selected_feed`).
- [ ] **Step 4:** `dashboard.py`: je Starter Karte „Nächste Fütterung“ (Mehl, drei Anteile, Notiz; Textfeld Verhältnis entfällt) und Karte „Eintrag bearbeiten“ (Auswahl, Datum, Uhrzeit, Mehl, drei Anteile, Notiz, Knopf „Korrektur übernehmen“, Knopf „Eintrag löschen“ mit Rückfrage) wie im Spec-Sketch. Generator lokal ausführen, JSON prüfen (alle Entity-IDs existieren in `get_states`).
- [ ] **Step 5:** `ssh haos /config/.git-backup.sh "Vor Sauerteig: geführte Eingabe"`; alten Dashboard-Stand sichern; Dashboard speichern; erneut lesen und Entity-IDs prüfen.
- [ ] **Step 6:** `bestand.md` ergänzen; Homelab-Änderungen dem User zum Commit nennen.
