# PetKeeper v0.3 — Feeding, Doses, Vet, Location

Decisions (user, 2026-11-30): meal times + missed alert + optional auto-feed; dose on care items;
vet contacts + appointments + HA calendar; link an existing tracker for location.

## Data (all new fields optional; old stored pets load unchanged, `.get()` with defaults)

Pet:
- `meals: [{id, time: "HH:MM"}]`, `auto_feed: bool` (press `feeder_entity` at each meal time)
- `vet_id: str|null` → global `vets`
- `appointments: [{id, when: "YYYY-MM-DDTHH:MM" (local), reason, notes}]`
- `location_entity: str|null` (device_tracker, Bermuda/room sensor, anything with a state)

Care item: `dose: str` (free text, e.g. "25 mg"), `history: [{date, dose}]` (newest last, max 50;
appended by every mark done).

Global: `vets: [{id, name, phone, address, notes}]`.

## Logic (models.py, pure)

`meal_state(meals, last_fed, now)` → `{next_meal: datetime|None, missed: bool}`.
Current meal = latest meal time today ≤ now. Missed when now ≥ meal + 60 min and not fed since
meal − 60 min. Resets at the next meal and at midnight.

## Entities

- `sensor.<pet>_next_meal` (timestamp), `binary_sensor.<pet>_meal_missed` (problem) — only when
  the pet has meals.
- `sensor.<pet>_location` mirrors the linked entity's state — only when set.
- `calendar.petkeeper` — appointments (1 h events) + next due date of each care item (all-day).
- `<care> due` sensor gains `dose` attribute.

Per-minute tick (in `__init__`): auto-feed at meal times (once per meal per day) and `notify()`
only when any pet's meal state changes.

## API

- `petkeeper.mark_done` gains optional `dose` (default: the item's dose) → appended to history.
- Websocket: `petkeeper/vet/save` → `{id}`, `petkeeper/vet/delete` (clears pets' `vet_id`);
  subscribe payload gains `vets`; enriched pet gains `next_meal`, `meal_missed`, `location`.

## Card

- Tile: "Meal missed" chip; location line ("📍 Kitchen").
- Detail: Next meal stat; dose under care items; Vet section (tap phone → `tel:`); upcoming
  appointments; mark-done view shows dose field (prefilled) + last 5 history entries.
- Editor tabs: Info, Care (+ dose), **Vet** (pick/add/edit vet, appointments), Weight,
  Devices (+ meals, auto-feed, location entity).

## Tasks

1. models + store: schemas, meal_state, vets, history, enrich → tests
2. services (dose/history, shared feed), tick (auto-feed, meal notify) → tests
3. entities: next_meal, meal_missed, location, calendar, dose attr → tests
4. websocket vets + payload; diagnostics redaction → tests
5. card + demo + README; browser check on demo; version 0.3.0
