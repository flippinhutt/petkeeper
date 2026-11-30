# PetKeeper Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Home Assistant custom integration + bundled dashboard card for pet profiles, care reminders and weight.

**Architecture:** Python integration keeps pets as plain JSON dicts in HA `Store`; pure functions compute due/status; entities and a websocket subscription re-render on change. One vanilla-JS card file (no build) is served by the integration and auto-registered.

**Tech Stack:** Python 3.14, Home Assistant 2026.3+, voluptuous, pytest-homeassistant-custom-component (run in Docker — HA does not run on Windows), vanilla Web Components.

**Spec:** `docs/superpowers/specs/2026-11-30-petkeeper-design.md`

## Global Constraints

- Domain `petkeeper`; manifest `version` = GitHub release tag; no `requirements`.
- `hacs.json`: `{"name": "PetKeeper", "homeassistant": "2026.3.0"}` (local brand icon needs 2026.3).
- Weights stored in kg; shown in HA unit system.
- All ids server-generated: `uuid4().hex[:12]` (no underscores — unique_ids split on `_`).
- Unique ids: `{pet}_age`, `{pet}_weight`, `{pet}_last_fed`, `{pet}_photo`, `{pet}_{care}_due`, `{pet}_{care}_overdue`.
- Card output must HTML-escape every user string.
- Writes over websocket are admin-only.

## Spec deviations (simplifications, update spec in Task 9)

- Photo resized **client-side** in the card (canvas → 512px JPEG); server validates magic bytes + 2 MB cap. No Pillow.
- "Due soon" days set in the integration **Options** flow, not a websocket settings command.
- No `coordinator.py`/dataclasses: `store.py` (`PetData`) holds dicts + listeners; `models.py` is pure functions.
- `attention` is a list of `{name, status}`.
- Weight graph lives in the detail popup (no separate enlarge).

## File map

```
custom_components/petkeeper/
  __init__.py  const.py  config_flow.py  models.py  store.py
  entity.py  sensor.py  binary_sensor.py  image.py
  services.py  services.yaml  websocket.py
  manifest.json  translations/en.json  brand/icon.png
  www/petkeeper-card.js
hacs.json  pyproject.toml  requirements_test.txt
dev/Dockerfile.test  dev/test.sh  dev/card-demo.html
.github/workflows/validate.yml
tests/conftest.py test_models.py test_store.py test_init.py test_entities.py test_services.py test_websocket.py
```

---

### Task 1: Tooling + models (pure logic)

**Files:** `pyproject.toml`, `requirements_test.txt`, `dev/Dockerfile.test`, `dev/test.sh`, `hacs.json`, `custom_components/petkeeper/{manifest.json,const.py,models.py}`, `tests/conftest.py`, `tests/test_models.py`

**Produces (models.py):**
- `BUILTIN_SPECIES`, `CATEGORIES`, `UNITS`, `new_id() -> str`
- `default_care(species: str) -> list[dict]` (Dog 6 items, Cat 4, other: Nail Trim 4w)
- `add_interval(start: date, n: int, unit: str) -> date` (month-end clamp)
- `next_due(item) -> date|None`, `item_status(item, today, due_soon_days) -> "ok"|"due_soon"|"overdue"`, `item_progress(item, today) -> float`
- `age_years(dob: str|None, today) -> float|None`
- `enrich_pet(pet, today, due_soon_days) -> dict` adds `care[*].next_due/days_left/status/progress`, `age`, `birthday`, `status`, `progress`, `days_left`, `attention`
- `CARE_SCHEMA`, `PET_SCHEMA` (voluptuous, `REMOVE_EXTRA`, strips computed and server-only fields like `photo`, `last_fed`)

**Tests (test_models.py):** month-end/leap/weeks/days intervals; status ok/due_soon/overdue/never-done/one-time; progress 19/30; age 4.0; enrich picks most urgent shown item and skips `show_on_card: False`; default_care names; schema strips `status`, rejects empty name and bad hex color.

- [ ] Write tooling files; `dev/test.sh` builds `dev/Dockerfile.test` (python:3.14-slim + requirements) and runs pytest with `MSYS_NO_PATHCONV=1`
- [ ] Write failing tests → `sh dev/test.sh tests/test_models.py` → FAIL
- [ ] Implement models.py → PASS
- [ ] Pin `pytest-homeassistant-custom-component` to installed version; commit

### Task 2: Store

**Files:** `store.py`, `tests/test_store.py`

**Produces:** `class PetData(hass, due_soon_days)` with `pets`, `custom_species`, `due_soon_days`, `photo_dir`; `async_load()`, `async_save()` (saves then `notify()`), `notify()`, `async_add_listener(cb) -> unsub`, `pet(id)`, `find_pet(ref)` (id or name, case-insensitive), `find_care(pet, ref)`, `upsert_pet(raw) -> dict` (validates, keeps `photo`/`photo_updated`/`last_fed` from old, assigns ids, sorts weights, records custom species, raises `vol.Invalid` for unknown id), `photo_path(pet)`, `write_photo(pet_id, raw, ext) -> filename`, `delete_photo(pet_id)` (sync, executor). `loaded_data(hass) -> PetData|None`.

**Tests:** load from `hass_storage`; upsert new pet + listener fires + custom species saved; update keeps server fields and ignores client `photo`; unknown id raises; find by name.

- [ ] Failing tests → implement → PASS → commit

### Task 3: Config flow, options, setup

**Files:** `__init__.py`, `config_flow.py`, `translations/en.json`, `tests/test_init.py`

- One-click user step, `single_config_entry`. Options flow: `due_soon_days` 0–60 (default 7); update listener sets `data.due_soon_days` and `notify()` (no reload).
- `async_setup_entry`: build `PetData`, load, `entry.runtime_data`, midnight `async_track_time_change(hour=0, minute=0, second=5)` → `notify()`, forward platforms.
- `async_setup`: register static path `/petkeeper/petkeeper-card.js`; `add_extra_js_url` with `?v=<version>` only if `"frontend" in hass.config.components`.

**Tests:** flow creates entry, second aborts; options change updates `due_soon_days`.

- [ ] Failing tests → implement → PASS → commit

### Task 4: Entities

**Files:** `entity.py`, `sensor.py`, `binary_sensor.py`, `image.py`, `tests/test_entities.py`

- `PetEntity` (device per pet, listener → write state if pet still exists), `CareEntity`.
- `async_sync_entities(hass, entry, data, add_entities, build, platform)` diffs unique ids on every notify: adds new, removes gone via entity registry.
- Sensors: age (yr), weight (kg, device_class weight), last_fed (timestamp), `<care> due` (date, attrs last_done/interval/category/status). Binary: `<care> overdue` (problem). Image: photo from `photo_dir`.
- Rename → update device registry name (done in websocket save).

**Tests (frozen 2026-11-20 12:00 Pacific):** states `sensor.thor_age`=4.0, weight 5.2, `sensor.thor_nexgard_due`=2026-12-01, overdue off; adding a never-done item creates overdue=on; removing item removes entity + registry entry; midnight tick flips overdue.

- [ ] Failing tests → implement → PASS → commit

### Task 5: Actions

**Files:** `services.py`, `services.yaml`, `tests/test_services.py`

- `mark_done` (`entity_id` list of due sensors, or `pet`+`care_item`; `date` default today; validate all targets before writing)
- `feed` (`pet`; presses `button`/`input_button`, else `homeassistant.turn_on` on `feeder_entity`; sets `last_fed`)
- `log_weight` (`pet`, `weight`, `unit` kg/lb default HA unit, `date`)

**Tests:** mark by entity → due 2026-12-15; by names default today → 2026-12-20; unknown pet → `ServiceValidationError`; feed calls mocked `button.press` and sets last_fed; 11 lb → ≈4.99 kg.

- [ ] Failing tests → implement → PASS → commit

### Task 6: Websocket API

**Files:** `websocket.py`, `tests/test_websocket.py`

- `petkeeper/subscribe` → result, then event `{pets: [enriched + photo_entity], species, default_care: {Dog, Cat, Other}}` on start and every notify.
- `petkeeper/pet/save` (admin) → `{id}`; `invalid_format` with humanized error; renames device.
- `petkeeper/pet/delete` (admin) → removes pet, photo file, device.
- `petkeeper/photo/upload` (admin) `{pet_id, data: base64}` → JPEG/PNG/WebP magic check, ≤2 MB.

**Tests:** subscribe payload + push after save; invalid save; read-only user → `unauthorized`; rename updates device; photo upload writes file, GIF rejected; delete removes file, device, entities.

- [ ] Failing tests → implement → PASS → commit

### Task 7: Card

**Files:** `custom_components/petkeeper/www/petkeeper-card.js`

- Classic script (no modules). `petkeeper-card` + `petkeeper-card-editor` (ha-form: pets, species_order, show_weight_graph, colors expandable). Registered in `window.customCards`.
- Subscribes once; re-renders main only when a JSON key of data/config/photo urls changes.
- Groups by species (config order, then Dog, Cat, then A–Z); single-pet group → big tile; status ring SVG, pill, chips, birthday icon.
- Native `<dialog>` (top layer) for: detail (stats, linked rows, optional weight SVG graph, care list → mark-done date view, Feed), editor (Info/Care/Weight/Devices tabs, draft object, two-tap delete, photo resize → upload after save).
- Errors: editor shows inline; service errors → `hass-notification` toast.

- [ ] Implement → commit

### Task 8: Demo page + browser check

**Files:** `dev/card-demo.html` (mock `hass`, stub `ha-card`/`ha-icon`, 4 enriched pets incl. a custom type)

- [ ] Serve with `python -m http.server`, open in Chrome, check: grouping, rings/pills/chips, detail, mark done, editor tabs, add pet with defaults, lb display, mobile width 375px. Screenshot. Commit.

### Task 9: CI, brand, docs

**Files:** `.github/workflows/validate.yml` (pytest via Docker-free python 3.14, hassfest, hacs/action), `brand/icon.png` (generated paw), README (2026.3 min, dev/test.sh), spec deviations section.

- [ ] Implement → commit → push

### Task 10: End-to-end in real HA

- [ ] `docker run` HA stable with `custom_components` mounted on port 8123; onboard; add PetKeeper; add card; create a pet with photo; mark done; screenshot. Fix anything found. Tag `v0.1.0` release only when user says so.
