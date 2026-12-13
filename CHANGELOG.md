# Changelog

## 1.14.0-jd.3 (Fork)

- The ratio (starter : flour : water) is entered with three numbers ("Starter share", "Flour share", "Water share"); it is still stored as text like `1:2:1,4`. A ratio that is not three numbers shows as unknown and stays unchanged until a number is set.
- Correct a feed in place: choose it in "Feed to edit" (the list now shows flour and ratio), then change date, time, flour, the three ratio shares and note in the "(correction)" entities, and press "Apply feed correction". The same entry changes in history and archive; no new entry is added. The schedule is recalculated, and snooze, delay and reminders reset, only when the time changed (to the minute).
- The correction fields always show the selected entry, also after a delete, a new feed, a restart or an `update_feed` call; feeds from before the fork take their values from the archive.

## 1.14.0-jd.2 (Fork)

- `record_feed` with a `fed_at` without time zone (e.g. from the action form) now means local time, like `update_feed` and `set_next_feed_due`; it was read as UTC.
- Two simultaneous "Fed now" presses record one feed; a reminder or feed saved while another change is writing is no longer overwritten.
- Reloading a starter (options change, restart) no longer fires due-soon/overdue events again for a state already reached.
- Unknown starter IDs in actions raise a validation error instead of an internal error.
- The feed archive sensor's `feeds` attribute holds the newest 200 feeds; the state still counts all, and the archive itself is unchanged.

## 1.14.0-jd.1 (Fork)

Fork of 1.14.0 by jdahlgruen. Domain, entities and stored data are unchanged.

- All runtime texts (push and audio reminders, action buttons, calendar, sensor values, durations, feed-edit labels, error messages) come from the translation files. English output is unchanged; adds a German translation.
- Adds per-feed flour, ratio and note: text entities "Flour", "Ratio", "Note" per starter, prefilled from the last feed; the note is cleared after each feed. "Fed now" and "Feed and refrigerate" use the current values.
- `record_feed` accepts optional `flour`, `ratio`, `note`; new service `update_feed` corrects a feed by ID (`fed_at`, `flour`, `ratio`, `note`).
- Adds an unlimited feed archive (`sourdough_manager.archive`) shared by all starters that survives removing a starter; existing feed history is imported once. New sensors: current flour, current ratio, feed archive (all records in the `feeds` attribute, not recorded).
- The starter nickname (entry title) can be changed in the options; device name follows, entity IDs stay.
- Notes: after changing the Home Assistant language, reload the integration. Clearing a field with `update_feed` (empty value) works from YAML or developer tools, not from the service form. Entity IDs of the new entities follow the system language at creation time.

## 1.14.0

- Adds a recent-feed selector with stable record IDs.
- Corrects a selected feed in place instead of appending duplicate history.
- Adds a delete-selected-feed action and recalculates the latest feed afterward.
- Updates the example dashboard with edit controls and deletion confirmation.
- Corrects the example dashboard's Fed now action target.

## 1.13.0

- Treats the scheduled feed time as guidance rather than a pass/fail deadline.
- Removes the misleading Missed feed count sensor and its stored counter.
- Uses neutral reminder wording that reports how long a feed has been due.
- Records the scheduled due time and minutes after due in new feed-history entries.

## 1.11.2

- Clearly identifies the minimum required setup and optional reminder integrations in the setup form, options form and README.

## 1.11.1

- Adds the repository-level HACS brand icon so the integration icon appears in HACS listings.

## 1.11.0

- Adds configurable Holiday Mode handling: suppress push only, suppress every reminder, or ignore Holiday Mode.
- Adds independent push, audio and light channel switches.
- Adds optional occupancy-aware audio using a configurable household-occupied binary sensor.
- Adds configurable audio/light escalation limits by reminder count and overdue duration.
- Adds a temporary Silent until next feed control.
- Adds expanded reminder status, channel and next-reminder diagnostics.

## 1.10.0

- Pauses all scheduled reminder channels while the configured existing holiday-mode binary sensor is on.
- Supports separate preferred feeding times for bench and refrigerated storage.
- Makes delay and manual deadline controls available only on the due date or while overdue.
- Adds Due today, Schedule status and Missed feed count sensors.
- Adds a Feed and refrigerate action.
- Adds an editable one-off next-feed deadline.
- Expands the example dashboard with conditional rescheduling and recent feed history.

## 1.9.0

- Add optional preferred feeding-time alignment.
- Add one-off deadline delays and a custom-deadline action.
- Retain the most recent 20 feed records.
- Add a feeding calendar and native starter event entity.
- Report deleted reminder targets through Home Assistant Repairs.
- Repair and validate the example dashboard.
- Add tag-driven GitHub release automation.

## 1.8.1

- Add complete push, audio and light reminder controls.
- Add reminder tests, snoozing, quiet hours and manual feed correction.
