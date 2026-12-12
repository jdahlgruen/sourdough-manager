# Geführte Eingabe: Verhältnis als Zahlen, Fütterungen bearbeiten

Stand 2026-12-12, Fork `jdahlgruen/sourdough-manager`, Ziel-Version `1.14.0-jd.3`.

## Warum

Der User füttert zwei Starter (Rye, White) mit wechselnden Verhältnissen (Anstellgut : Mehl : Wasser).
Heute ist das Verhältnis ein Freitextfeld, und ein Eintrag lässt sich im Dashboard nicht bearbeiten:
„Fütterung nachtragen“ legt immer einen neuen Eintrag an. Er wollte die Rye-Fütterung vom 09.12. 17:00
ändern und bekam einen zweiten Eintrag. Er will eine Eingabe, die ihn führt: Zahlen statt Text, und ein
klarer Weg, einen vorhandenen Eintrag zu ändern.

## Ziele

1. Verhältnis wird über drei Zahlen eingegeben (Anstellgut, Mehl, Wasser, in Teilen, eine Nachkommastelle),
   für die nächste Fütterung und beim Bearbeiten.
2. Ein vorhandener Eintrag (letzte 20 je Starter) lässt sich im Dashboard auswählen; Datum, Uhrzeit,
   Mehl, Verhältnis und Notiz zeigen dann dessen Werte, und „Korrektur übernehmen“ ändert genau diesen
   Eintrag (Starter-Verlauf und Archiv), ohne einen neuen anzulegen.
3. Die Auswahlliste zeigt genug, um den Eintrag zu erkennen: Zeit, Ort, Mehl, Verhältnis.

## Nicht-Ziele

- Einträge älter als die letzten 20 je Starter bearbeiten (die bleiben über die Aktion `update_feed` erreichbar).
- Gramm-Eingabe, Rezepte, Vorlagen.
- Eigene Lovelace-Karte (JavaScript).
- Änderungen am Datenformat des Archivs: `ratio` bleibt ein Text wie `1:2:1,4`.

## Anti-Ziele

- Bestehende Daten (Archiv, Verlauf, `next_ratio`) dürfen nicht verloren gehen oder umgeschrieben werden.
- Die bisherigen Aktionen `record_feed`/`update_feed` (Feld `ratio` als Text) dürfen nicht brechen.
- Kein zweiter, abweichender Korrekturweg: Zeit-Korrektur und Feld-Korrektur laufen über denselben Knopf.

## Ansätze

- **A, Integration im Fork erweitern (gewählt):** neue Zahlen- und Text-Entitäten, vorhandener
  Auswahl-/Korrekturablauf ausgebaut, Dashboard zeigt sie. Läuft in App und Tablet ohne Zusatz.
  Kosten: Release, mehr Entitäten je Starter, Upstream-Merges schwerer, nur letzte 20 bearbeitbar.
- **B, nur Skripte und Dashboard:** kein Release, aber Skript-Felder können keine wechselnde Eintragsliste
  zeigen; Bearbeiten nur „letzter Eintrag“. Verworfen: reicht für ältere Einträge nicht.
- **C, eigene Dashboard-Karte:** schönste Bedienung, jeder Archiv-Eintrag bearbeitbar, aber eigenes
  Frontend-Projekt mit Pflege und Installation. Verworfen: zu groß für den Nutzen.

Der User hat A gewählt.

## Entscheidungen

### Verhältnis als drei Zahlen ohne neues Speicherformat

- Gespeichert wird weiter der Text in `next_ratio` bzw. im Feld `ratio` des Eintrags.
- Drei `number`-Entitäten je Zweck lesen und schreiben diesen Text:
  - Nächste Fütterung: „Anteil Anstellgut“, „Anteil Mehl“, „Anteil Wasser“ (Keys `next_ratio_starter`,
    `next_ratio_flour`, `next_ratio_water`).
  - Bearbeiten: dieselben drei mit Zusatz „(Korrektur)“ (Keys `edit_ratio_starter|flour|water`).
- Lesen: Text wird an `:` getrennt, Komma oder Punkt als Dezimalzeichen. Genau drei Zahlen → Werte;
  sonst (leer, Freitext) → alle drei `None` (Entität zeigt „unbekannt“).
- Schreiben einer Zahl: fehlende andere Teile werden mit den Standardwerten `1`, `1`, `1` ergänzt, dann
  Text neu gebaut. Format: Dezimalkomma, ohne überflüssige Nullen (`1`, `0,7`, `1,4`), Trenner `:`.
- Wertebereich 0–50, Schritt 0,1, Eingabemodus Feld (`box`).
- Das Textfeld „Verhältnis“ bleibt (Kompatibilität, Aktionen), wird aber nicht mehr im Dashboard gezeigt.

### Bearbeiten-Zustand

- Neue Schlüssel im Starter-Speicher: `edit_flour`, `edit_ratio`, `edit_note` (Standard `None`,
  über `migrate_storage` ergänzt; `SCHEMA_VERSION` bleibt 8, da nur Schlüssel dazukommen).
- `select_feed(id)` setzt neben `feed_edit_at` auch diese drei aus dem gewählten Eintrag. Fehlt ein Feld im
  Verlaufseintrag (ältere Einträge vor dem Fork), wird der Archiv-Eintrag mit derselben ID genommen.
- Nach einer neuen Fütterung ist der neue Eintrag ausgewählt (wie heute); die `edit_*`-Felder werden dabei
  aus dieser Fütterung gesetzt.
- Neue Entitäten „Mehl (Korrektur)“ und „Notiz (Korrektur)“ (`text`), plus die drei Zahlen oben.
  Sie sind nur verfügbar, wenn ein Eintrag ausgewählt ist (wie Datum/Uhrzeit heute).
- Ändern dieser Entitäten ändert nur den Bearbeiten-Zustand, nicht den Eintrag.

### Korrektur übernehmen

- „Korrektur übernehmen“ schreibt Zeit **und** Mehl/Verhältnis/Notiz in den ausgewählten Eintrag
  (Verlauf und Archiv).
- Nur wenn sich die Zeit geändert hat, läuft der bisherige Zeit-Korrekturweg (`apply_selected_feed_edit`):
  er rechnet den Zeitplan neu und setzt Verschiebung, Schlummern und Erinnerungszähler zurück. Eine reine
  Feld-Korrektur (z. B. Tippfehler in der Notiz) lässt diesen Zustand unberührt. *(Entscheidung Claude:
  eine Notiz-Korrektur soll kein aktives Schlummern oder Verschieben aufheben.)*
- Die `edit_*`-Felder werden immer aus dem ausgewählten Eintrag befüllt: bei `select_feed`, nach einer neuen
  Fütterung, nach dem Löschen (neue Auswahl) und beim Laden der Integration, falls ein Eintrag ausgewählt ist.
  So kann ein leeres Korrekturfeld nie unbemerkt Daten eines Eintrags löschen. *(Entscheidung Claude.)*
- Leere Felder: leeres Mehl/Notiz leert das Feld im Eintrag (bewusst, damit man eine Notiz entfernen kann).
- `next_flour`/`next_ratio` werden danach wie heute aus dem neuesten Archiv-Eintrag vorbelegt, falls leer.

### Auswahlliste

- Beschriftung: `{when} — {location}` wird zu `{when} — {location} · {flour} · {ratio}`; fehlende Teile
  entfallen samt Trenner. Englisch und Deutsch über die Übersetzungsdateien.

### Dashboard (Homelab, `services/homeassistant/sourdough_manager/dashboard.py`)

Teil dieses Vorhabens. Repo `~/Entwicklung/Homelab` (in der Sandbox schreibgeschützt; Schreiben nur mit
Freigabe). Ablauf nach dem Release: User aktualisiert über den Marketplace, danach Entity-IDs der neuen
Entitäten auf HAOS nachschlagen, Dashboard-Generator anpassen, Dashboard speichern. Für das Speichern wird
vorher mit Freigabe des Users ein Websocket-Weg auf HAOS wiederhergestellt (`/root/hews.py` neu anlegen;
Stand und Inhalt siehe Homelab-README).

Je Starter:

```
[ Nächste Fütterung ]
  Mehl ______________
  Anstellgut [ 1 ]  Mehl [ 1 ]  Wasser [ 0,7 ]
  Notiz ______________
[ Eintrag bearbeiten ]
  Eintrag   [ Mi, 09.12.2026 um 17:00 — Kühlschrank · Roggen 1150 · 1:1:1 ▾ ]
  Datum [09.12.2026]  Uhrzeit [17:00]
  Mehl ______________
  Anstellgut [ 1 ]  Mehl [ 1 ]  Wasser [ 1 ]
  Notiz ______________
  [Korrektur übernehmen]   [Eintrag löschen (mit Rückfrage)]
```

„Fütterung nachtragen“ bleibt für neue Einträge mit Zeit.

## Randbedingungen

- Upstream-Code möglichst wenig anfassen; neue Logik in Fork-Dateien (`feed_archive.py`, neue Plattform-
  Datei für `number`), Plattform `number` in `PLATFORMS` ergänzen.
- Entity-IDs neuer Entitäten entstehen aus dem Namen in der Systemsprache (Deutsch); das Dashboard muss sie
  nach dem Update auf HAOS nachschlagen.
- Einspielen auf HAOS: Release über Marketplace durch den User; Dashboard über Websocket. `/root/hews.py`
  fehlt derzeit auf HAOS und muss vor dem Einspielen wiederhergestellt oder ersetzt werden (mit Freigabe).
- Tests für: Parsen/Formatieren des Verhältnisses (Komma, Punkt, Freitext, leer), `select_feed` belegt
  `edit_*` (auch Rückgriff aufs Archiv), „Korrektur übernehmen“ ändert genau einen Eintrag in Verlauf und
  Archiv und legt keinen neuen an.

## Dem Builder überlassen

- Namen der Übersetzungsschlüssel, Icons, Reihenfolge der Entitäten auf der Geräteseite.
- Ob die Zahlen-Entitäten eine gemeinsame Klasse mit Parameter (Ziel `next`/`edit`, Teil 0–2) bekommen.
