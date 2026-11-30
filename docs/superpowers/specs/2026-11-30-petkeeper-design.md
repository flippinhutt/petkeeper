# PetKeeper — Design Spec

Date: 2026-11-30
Status: Approved in brainstorming, pending spec review

## 1. Goal

A Home Assistant custom integration plus a bundled dashboard card for managing household pets:
profile stats, photo, weight history, recurring care (vaccines, grooming, meds, nails), and optional
links to existing HA device entities (fountains, feeders, litter boxes).

Distributed through the Home Assistant Marketplace (HA 2026.11+, HACS built into core) and still
installable with standalone HACS on HA 2026.10 and older.

### Out of scope (v1)

- Pet location / room tracking (BLE etc.)
- Vet appointments, insurance, document storage
- Multi-household / per-user permissions beyond HA admin
- Food inventory, feeding schedules (only a "last fed" timestamp)

## 2. Architecture

```
custom_components/petkeeper/
  __init__.py        setup, register card JS, websocket API, actions
  manifest.json      domain "petkeeper", config_flow true, version = release tag
  config_flow.py     single-instance, one-click (no form)
  store.py           load/save via homeassistant.helpers.storage.Store (key "petkeeper")
  models.py          dataclasses Pet, CareItem, WeightEntry, LinkedRow; due-date math
  coordinator.py     holds data, notifies entities on change, midnight refresh for due/overdue
  sensor.py          age, weight, last_fed, <care>_due
  binary_sensor.py   <care>_overdue
  image.py           photo
  websocket.py       CRUD for card editor + photo upload
  services.yaml      mark_done, feed, log_weight
  translations/en.json
  brand/icon.png
  www/petkeeper-card.js   single-file vanilla web component, no build step
hacs.json            {"name": "PetKeeper", "homeassistant": "2026.3.0"}
README.md
tests/
```

- Storage: HA `Store` → `/config/.storage/petkeeper` (included in HA backups).
- Photos: `/config/petkeeper/photos/<pet_id>.<ext>`, resized server-side to max 512px, served only
  through the `image` entity (authenticated), never a public static path.
- Card JS is served from the integration via a registered static path and auto-added with
  `frontend.add_extra_js_url`, so users never add a dashboard resource by hand.
- No external Python requirements.

## 3. Data model

### Pet
| Field | Type | Notes |
|---|---|---|
| id | str (uuid) | |
| name | str | required |
| species | str | Dog, Cat, Rabbit, Bird, Fish, Reptile, or any custom string |
| breed, color | str? | |
| sex | "male" / "female" / "unknown" | |
| fixed | bool? | spayed/neutered |
| dob | date? | drives age sensor and birthday icon |
| adoption_date | date? | optional |
| microchip | str? | |
| notes | str? | |
| accent_color | hex str | name + ring glow; default picked per species |
| photo | str? | filename |
| weights | list[WeightEntry] | {date, value}; stored in kg, shown in HA unit system (kg/lb) |
| care | list[CareItem] | |
| linked_rows | list[LinkedRow] | {label, entity_id} |
| feed_enabled | bool | shows Feed button |
| feeder_entity | str? | button/switch/script pressed on Feed |
| last_fed | datetime? | |

Custom species strings are stored globally (`custom_species: list[str]`) so they appear in the
species dropdown for later pets.

### CareItem
| Field | Type | Notes |
|---|---|---|
| id | str | |
| name | str | e.g. "Nail Trim" |
| category | "vaccine" / "grooming" / "med" / "custom" | |
| last_done | date? | |
| interval | {n: int, unit: days/weeks/months/years}? | null = one-time |
| show_on_card | bool | default true |
| notes | str? | |

`next_due = last_done + interval` (month/year math clamps to end of month).
Status: `overdue` if next_due < today; `due_soon` if within `due_soon_days` (global setting,
default 7); else `ok`. Items with no last_done are `overdue` if they have an interval.

### Default care items on new pet (user can uncheck/edit in the add dialog)
| Species | Items |
|---|---|
| Dog | Nail Trim 4w, Bath 4w, Flea/Tick 1mo, Heartworm 1mo, Rabies 1y, DHPP 1y |
| Cat | Nail Trim 3w, Flea 1mo, Rabies 1y, FVRCP 1y |
| Other | Nail Trim 4w |

## 4. Entities (one HA device per pet)

| Entity | Type | State |
|---|---|---|
| `sensor.<pet>_age` | sensor | years (float, 1 decimal); attr: dob, adoption_date |
| `sensor.<pet>_weight` | sensor | latest weight, device_class weight |
| `sensor.<pet>_last_fed` | sensor | timestamp |
| `sensor.<pet>_<care>_due` | sensor | date; attrs: last_done, interval, category, status |
| `binary_sensor.<pet>_<care>_overdue` | binary_sensor | on when overdue, device_class problem |
| `image.<pet>_photo` | image | photo |

Entities are added/removed live when pets or care items change (no reload).

## 5. Actions

| Action | Fields |
|---|---|
| `petkeeper.mark_done` | `entity_id` (a care due sensor) or `pet` + `care_item`; `date` (default today) |
| `petkeeper.feed` | `pet`; presses `feeder_entity` if set, sets `last_fed` = now |
| `petkeeper.log_weight` | `pet`, `weight`, `date` (default today) |

## 6. Websocket API (card ↔ integration)

`petkeeper/get` (all data + settings), `petkeeper/pet/save`, `petkeeper/pet/delete`,
`petkeeper/photo/upload` (base64, max 10 MB before resize), `petkeeper/settings/save`,
`petkeeper/subscribe` (push on change). Admin-only for writes. Input validated with voluptuous.

## 7. Card (`custom:petkeeper-card`)

### Layout
- Groups pets by species: Dogs, Cats, then others; order configurable. Divider between groups.
- A group with 1 pet → large row (photo left, name, subtitle, chips).
- A group with 2+ pets → compact 2-column grid.
- Visual style: flat dark card, round photo with **status ring** (reference: user's second screenshot).

### Pet tile
- Ring color: ok / due_soon / overdue (worst care item with `show_on_card`). Ring fill = elapsed
  fraction of the most urgent item's interval.
- Pill under photo: time to next due ("3d", "2w") or late ("2d late").
- Name (accent color), subtitle "Breed · 4 yrs", 🎂 icon on birthday.
- Chips for items due soon / overdue.

### Detail popup (tap tile)
- Weight + optional line graph (card option `show_weight_graph`, default false; inline SVG,
  no chart library; plotted from weight history so back-dated entries are correct).
- Care list with ✓ / ✗, due date and "in N days" / "N days late"; tap → Mark done (date picker).
- Linked rows (live entity states), Feed button if enabled.
- Pencil → editor.

### Editor (dialog, 4 tabs)
Info (all pet fields + photo upload + accent color), Care (add/edit/delete, show_on_card),
Weight (add/delete entries), Devices (linked rows, feed toggle, feeder entity).
"+" on the card adds a pet with species-based default care items.

### Card config (visual editor)
`pets` (all or list), `species_order`, `show_weight_graph`, `colors: {ok, due_soon, overdue}`.
Defaults: green / amber / red. Everything else follows the HA theme.

## 8. Error handling
- Websocket errors return a message shown as a toast in the card; dialog stays open, no data lost.
- Corrupt/unknown store version → migrate function; never silently drop data.
- Missing photo file → image entity falls back to a species icon.
- Linked entity missing → row shows "unavailable".

## 9. Testing
- pytest + `pytest-homeassistant-custom-component`: due-date math (month-end clamping, one-time
  items, missing last_done), status thresholds, store round-trip + migration, actions, entity
  add/remove on change, websocket validation.
- Card: `dev/card-demo.html` with a mocked `hass` object and fake pets for browser checks.
- CI: GitHub Actions running pytest, `hacs/action` (category integration), `hassfest`.
- Final: run in HA Docker container, screenshot the card.

## 10. Distribution
- Public GitHub repo `petkeeper`, `hacs.json` at root, releases via GitHub Releases
  (manifest `version` must equal tag).
- Install: Settings → Marketplace → Add from link → repo URL → Install → restart if prompted →
  Settings → Devices & services → Add integration → PetKeeper.

## 11. Implementation deviations (2026-11-30)

Simplifications made while building v1; they replace the matching parts above.

- Minimum Home Assistant is **2026.3** (needed for the local brand icon).
- Photos are resized **in the card** (canvas → 512 px JPEG) before upload. The server checks
  JPEG/PNG/WebP magic bytes and a 2 MB cap. No Pillow dependency.
- The "due soon" window is set in the integration **Options** (Settings → Devices & services →
  PetKeeper → Configure), not a websocket settings command. `petkeeper/get` and
  `petkeeper/settings/save` are dropped; `petkeeper/subscribe` sends everything.
- No `coordinator.py` or dataclasses: `store.py` (`PetData`) keeps pets as plain dicts plus
  change listeners; `models.py` holds pure functions and voluptuous schemas.
- The card's `attention` list is `{name, status}` items.
- The weight graph lives in the detail popup.
- Missing photo: the card shows the species icon; the image entity has no image.
