# PetKeeper

Pet management for Home Assistant. Track every pet's profile, photo, weight and recurring care
(vaccines, grooming, meds, nail trims), see who needs attention at a glance on a dashboard card,
and build automations around it.

> **Status: in development.** The design is final (see
> [`docs/superpowers/specs/2026-11-30-petkeeper-design.md`](docs/superpowers/specs/2026-11-30-petkeeper-design.md));
> code is not released yet. This README describes v1 as designed.

---

## Features

### Pet profiles
- Name, type (Dog, Cat, Rabbit, Bird, Fish, Reptile — or **any custom type**; custom types are remembered)
- Breed, color, sex, spayed/neutered
- Date of birth (drives the age sensor and a 🎂 birthday icon)
- Adoption date (optional)
- Microchip ID and free-text notes
- Photo — upload straight from your phone in the card editor
- Accent color per pet

### Weight tracking
- Full weight history (add back-dated entries)
- Shown in kg or lb based on your Home Assistant unit system
- Optional weight graph on the card
- 30-day weight trend, and an optional goal range (**Weight out of range** turns on outside it)

### Care items
One flexible list per pet. Each item has a name, a category (**vaccine, grooming, med, custom**),
the date it was last done, and an optional repeat interval (days / weeks / months / years).

New pets start with suggested items you can uncheck or edit:

| Type | Suggested items |
|---|---|
| Dog | Nail Trim (4 wk), Bath (4 wk), Flea/Tick (1 mo), Heartworm (1 mo), Rabies (1 yr), DHPP (1 yr) |
| Cat | Nail Trim (3 wk), Flea (1 mo), Rabies (1 yr), FVRCP (1 yr) |
| Other | Nail Trim (4 wk) |

Suggestions are starting points only — follow your vet's schedule.

Each item is **on time**, **due soon** (within 7 days by default) or **overdue**.

### Medication doses
- Give care items a dose (e.g. "25 mg", "1 chew")
- Every **Mark done** records the date, dose and who did it; the last entries show when you mark it done

### Feeding schedule
- Meal times per pet (e.g. 07:00 and 18:00)
- **Meal missed** turns on after a meal time if nobody pressed **Feed** (60 minutes by default, set per pet)
- Optional auto-feed: PetKeeper presses the pet's feeder button/switch/script at each meal time
- Records who fed the pet (your Home Assistant user name, or "Auto-feed")

### Food stock (shared)
- Create foods (e.g. "Kibble", "Cat food") with how much is left, in any unit (g, cups, cans), and
  pick one per pet — pets on the same food **share its stock**; change it anywhere and it changes for all
- Give each meal a portion; each Feed takes the nearest meal's portion from that pet's food
- `sensor.<food>_left` and `sensor.<food>_days_left` (days counts every pet eating it), so you can
  automate a "buy food" reminder; `petkeeper.add_food` refills

### Vet contacts & appointments
- Vet contacts (name, phone, address, notes) shared between pets; tap the phone number to call
- Appointments per pet, shown on the card and in the **PetKeeper calendar** together with care due dates
- Add, move or delete appointments from Home Assistant's **Calendar** too — start the title with the
  pet's name, e.g. `Zoe: Dental` (care due dates there are read-only)

### Location
- Link any existing tracker or room sensor (e.g. a GPS collar `device_tracker`, a Bermuda BLE area
  sensor); the card shows where the pet is and `sensor.<pet>_location` mirrors it

### Linked devices (optional)
- Show any existing HA entity on a pet, e.g. `Water: sensor.fountain_ml`
- Feed button that records "last fed" and can press a feeder button/switch/script

### Dashboard card
- Pets grouped by type — dogs on one row, cats on the next, and so on
- Round photo with a **status ring**: green on time, amber due soon, red overdue; the ring fills
  as the next item approaches its due date
- Pill under the photo with time until the next item ("3d", "2d late")
- Chips for items that need attention
- Tap a pet for details: weight (+ graph), full care list with **Mark done**, linked devices, Feed
- Pencil opens the editor: **Info / Care / Vet / Weight / Devices** tabs
- Editable colors: accent per pet, ring colors per card; everything else follows your HA theme
- Visual card editor — no YAML required

---

## Requirements

- Home Assistant **2026.3** or newer
- Admin user to install and to edit pets

## Installation

### Home Assistant 2026.11+ (built-in Marketplace)

1. Go to **Settings → Marketplace**.
2. Select **Add from link** (upper right).
3. Enter `https://github.com/flippinhutt/petkeeper` and select **Add**. If asked for a type, choose **Integration**.
   - First time adding a link: the Marketplace asks you to connect GitHub (device sign-in code).
4. Open **PetKeeper** and select **Install**.
5. If a restart is requested, do it from **Settings → System → Repairs**.
6. Go to **Settings → Devices & services → Add integration → PetKeeper**. No form — one click.

### Home Assistant 2026.10 or older (HACS)

1. **HACS → ⋮ → Custom repositories**.
2. Repository `https://github.com/flippinhutt/petkeeper`, type **Integration** → **Add**.
3. Search **PetKeeper** → **Download**.
4. Restart Home Assistant.
5. **Settings → Devices & services → Add integration → PetKeeper**.

### Manual

1. Copy `custom_components/petkeeper` into `/config/custom_components/`.
2. Restart Home Assistant.
3. **Settings → Devices & services → Add integration → PetKeeper**.

The dashboard card is registered automatically — no dashboard resource to add.

---

## Adding the card

Edit a dashboard → **Add card** → **By card** tab → search **PetKeeper**. On Home Assistant 2026.6+ it is
also suggested in the **By entity** tab when you pick a pet's entity (or the PetKeeper update entity).
Or in YAML:

```yaml
type: custom:petkeeper-card
```

### Card options

| Option | Default | Description |
|---|---|---|
| `title` | `Pets` | Card title |
| `pets` | all | List of pet names to show |
| `species_order` | `[Dog, Cat]` then others A–Z | Order of type groups |
| `show_weight_graph` | `false` | Show weight graph in the pet details |
| `colors.ok` | green | Ring color when everything is on time |
| `colors.due_soon` | amber | Ring color when something is due soon |
| `colors.overdue` | red | Ring color when something is overdue |

```yaml
type: custom:petkeeper-card
pets: [Thor, Lowkey, Smokey]
species_order: [Cat, Dog]
show_weight_graph: true
colors:
  ok: "#4caf50"
  due_soon: "#ffc107"
  overdue: "#f44336"
```

---

## Entities

Each pet becomes a device. Example for a pet named Thor with a care item "NexGard":

| Entity | Description |
|---|---|
| `sensor.thor_age` | Age in years |
| `sensor.thor_weight` | Latest weight |
| `sensor.thor_last_fed` | Last fed timestamp |
| `image.thor_photo` | Photo |
| `sensor.thor_nexgard_due` | Next due date (attributes: last done, interval, category, status) |
| `binary_sensor.thor_nexgard_overdue` | On when overdue |
| `sensor.thor_next_meal` | Next meal time (only with meal times) |
| `binary_sensor.thor_meal_missed` | On when a meal was missed (only with meal times) |
| `sensor.thor_location` | State of the linked tracker (only when linked) |
| `calendar.petkeeper` | All pets' vet appointments and care due dates (appointments editable) |
| `sensor.kibble_left` / `sensor.kibble_days_left` | Per shared food: stock and days it lasts for all pets on it |
| `binary_sensor.thor_weight_out_of_range` | On when weight is outside the goal (only with a goal) |

Entities appear and disappear as you add or remove pets and care items — no restart.

## Actions

| Action | Fields |
|---|---|
| `petkeeper.mark_done` | `entity_id` (one or more `_due` sensors) **or** `pet` + `care_item`; optional `date` (default today), optional `dose` (default the item's dose) |
| `petkeeper.feed` | `pet`; presses the feeder if set, records last fed and who, takes the meal portion from stock |
| `petkeeper.add_food` | `food` (name) **or** `pet` (refills that pet's food), `amount` (in the food's unit; negative to remove) |
| `petkeeper.log_weight` | `pet`, `weight`, optional `unit` (`kg`/`lb`, default your unit system), optional `date` |

## Care reminders blueprint

[![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fflippinhutt%2Fpetkeeper%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fpetkeeper%2Fcare_reminders.yaml)

Sends one phone notification per overdue care item every day at a time you pick (optionally also
items due soon). Each notification has a **Mark done** button. New pets and care items are picked up
automatically — no need to edit the automation. Needs the Home Assistant Companion app.

## Automation examples

Notify when any care item becomes overdue:

```yaml
alias: Pet care overdue
triggers:
  - trigger: state
    entity_id:
      - binary_sensor.thor_nexgard_overdue
      - binary_sensor.thor_nail_trim_overdue
    to: "on"
actions:
  - action: notify.mobile_app_phone
    data:
      message: "{{ state_attr(trigger.entity_id, 'friendly_name') }}"
```

Mark NexGard done from an NFC tag on the treat jar:

```yaml
alias: NexGard given
triggers:
  - trigger: tag
    tag_id: nexgard-jar
actions:
  - action: petkeeper.mark_done
    target:
      entity_id: sensor.thor_nexgard_due
```

---

## Data & privacy

- All data stays local in `/config/.storage/petkeeper` and is included in Home Assistant backups.
- Photos are stored in `/config/petkeeper/photos/`, resized to 512 px, and only served to
  logged-in users through the image entity.
- No cloud services, no external Python dependencies.

## Development

Tests run in Docker (Home Assistant does not run on Windows):

```bash
sh dev/test.sh            # all tests
sh dev/test.sh -k models  # pytest args pass through
```

On Linux/macOS you can also use a venv: `pip install -r requirements_test.txt && pytest`.

Card preview without Home Assistant: run `python -m http.server` in the repo root and open
`http://localhost:8000/dev/card-demo.html` (mocked data; add `?lb` for pounds, `?user` for a non-admin view).

CI runs pytest, `hassfest`, the HACS validation action and a card syntax check on every push.

## Roadmap (not in v1)

- Recurring appointments
- Multiple people: per-user reminders

## License

MIT
