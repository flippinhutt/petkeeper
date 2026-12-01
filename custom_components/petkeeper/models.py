"""Pet data shapes and pure due-date logic. Pets are plain dicts."""

from __future__ import annotations

import calendar
from datetime import date, datetime, time, timedelta
from uuid import uuid4

import voluptuous as vol

BUILTIN_SPECIES = ["Dog", "Cat", "Rabbit", "Bird", "Fish", "Reptile"]
CATEGORIES = ["vaccine", "grooming", "med", "custom"]
UNITS = ["days", "weeks", "months", "years"]
SEXES = ["male", "female", "unknown"]
STATUS_RANK = {"overdue": 0, "due_soon": 1, "ok": 2}
DEFAULT_MEAL_GRACE_MIN = 60
MAX_HISTORY = 50

_DEFAULTS = {
    "Dog": [
        ("Nail Trim", "grooming", 4, "weeks"),
        ("Bath", "grooming", 4, "weeks"),
        ("Flea/Tick", "med", 1, "months"),
        ("Heartworm", "med", 1, "months"),
        ("Rabies", "vaccine", 1, "years"),
        ("DHPP", "vaccine", 1, "years"),
    ],
    "Cat": [
        ("Nail Trim", "grooming", 3, "weeks"),
        ("Flea", "med", 1, "months"),
        ("Rabies", "vaccine", 1, "years"),
        ("FVRCP", "vaccine", 1, "years"),
    ],
    "Other": [("Nail Trim", "grooming", 4, "weeks")],
}


def new_id() -> str:
    """Short id without underscores (unique_ids are split on '_')."""
    return uuid4().hex[:12]


def default_care(species: str) -> list[dict]:
    """Suggested care items for a new pet."""
    return [
        {
            "id": new_id(),
            "name": name,
            "category": category,
            "last_done": None,
            "interval": {"n": n, "unit": unit},
            "show_on_card": True,
            "notes": "",
        }
        for name, category, n, unit in _DEFAULTS.get(species, _DEFAULTS["Other"])
    ]


def add_interval(start: date, n: int, unit: str) -> date:
    """Add n units to start; months/years clamp to the end of the month."""
    if unit == "days":
        return start + timedelta(days=n)
    if unit == "weeks":
        return start + timedelta(weeks=n)
    years, month0 = divmod(start.month - 1 + (n * 12 if unit == "years" else n), 12)
    year = start.year + years
    day = min(start.day, calendar.monthrange(year, month0 + 1)[1])
    return date(year, month0 + 1, day)


def next_due(item: dict) -> date | None:
    """Next due date, or None for never-done or one-time items."""
    interval, last = item.get("interval"), item.get("last_done")
    if not interval or not last:
        return None
    return add_interval(date.fromisoformat(last), interval["n"], interval["unit"])


def item_status(item: dict, today: date, due_soon_days: int) -> str:
    """ok / due_soon / overdue."""
    due = next_due(item)
    if due is None:
        return "overdue" if item.get("interval") and not item.get("last_done") else "ok"
    if due < today:
        return "overdue"
    return "due_soon" if (due - today).days <= due_soon_days else "ok"


def item_progress(item: dict, today: date) -> float:
    """Elapsed fraction of the current interval, 0..1."""
    due = next_due(item)
    if due is None:
        return 1.0 if item.get("interval") and not item.get("last_done") else 0.0
    last = date.fromisoformat(item["last_done"])
    span = (due - last).days
    return min(1.0, max(0.0, (today - last).days / span)) if span > 0 else 1.0


def age_years(dob: str | None, today: date) -> float | None:
    """Age in years, one decimal."""
    if not dob:
        return None
    return round((today - date.fromisoformat(dob)).days / 365.25, 1)


def meal_state(
    meals: list[dict], last_fed: datetime | None, now: datetime, grace_min: int = DEFAULT_MEAL_GRACE_MIN
) -> dict:
    """Next meal time and whether the current meal was missed (not fed within grace_min of it)."""
    grace = timedelta(minutes=grace_min)
    times = sorted(m["time"] for m in meals)
    if not times:
        return {"next_meal": None, "missed": False}

    def at(day: date, hhmm: str) -> datetime:
        hour, minute = map(int, hhmm.split(":"))
        return datetime.combine(day, time(hour, minute), tzinfo=now.tzinfo)

    today = [at(now.date(), t) for t in times]
    past = [t for t in today if t <= now]
    future = [t for t in today if t > now]
    missed = bool(past) and now >= past[-1] + grace and (
        last_fed is None or last_fed < past[-1] - grace
    )
    return {
        "next_meal": future[0] if future else at(now.date() + timedelta(days=1), times[0]),
        "missed": missed,
    }


def pet_meal_state(pet: dict, now: datetime) -> dict:
    """meal_state for a stored pet."""
    fed = pet.get("last_fed")
    return meal_state(
        pet.get("meals") or [],
        datetime.fromisoformat(fed) if fed else None,
        now,
        pet.get("meal_grace_min") or DEFAULT_MEAL_GRACE_MIN,
    )


def nearest_meal(meals: list[dict], now: datetime) -> dict | None:
    """Meal whose time of day is closest to now (wrapping around midnight)."""
    minutes = now.hour * 60 + now.minute

    def distance(meal: dict) -> int:
        hour, minute = map(int, meal["time"].split(":"))
        diff = abs(hour * 60 + minute - minutes)
        return min(diff, 1440 - diff)

    return min(meals, key=distance, default=None)


def daily_portion(meals: list[dict]) -> float:
    return sum(m.get("portion") or 0 for m in meals)


def food_days_left(food: dict | None, pets: list[dict]) -> float | None:
    """Days a shared food lasts at the combined daily portions of every pet eating it."""
    if not food or food.get("stock") is None:
        return None
    daily = sum(daily_portion(p.get("meals") or []) for p in pets if p.get("food_id") == food["id"])
    return round(food["stock"] / daily, 1) if daily > 0 else None


def weight_trend(weights: list[dict], today: date, days: int = 30) -> float | None:
    """Change in kg from the reading at or before `days` ago to the latest (None if unknown)."""
    if len(weights) < 2:
        return None
    cutoff = (today - timedelta(days=days)).isoformat()
    older = [w for w in weights[:-1] if w["date"] <= cutoff]
    base = older[-1] if older else weights[0]
    return round(weights[-1]["value"] - base["value"], 2)


def weight_status(pet: dict) -> str | None:
    """low / high / ok against the pet's goal range, or None without a goal or weight."""
    weights, low, high = pet.get("weights") or [], pet.get("weight_min"), pet.get("weight_max")
    if not weights or (low is None and high is None):
        return None
    value = weights[-1]["value"]
    if low is not None and value < low:
        return "low"
    if high is not None and value > high:
        return "high"
    return "ok"


def _is_birthday(dob: str | None, today: date) -> bool:
    if not dob:
        return False
    born = date.fromisoformat(dob)
    return (born.month, born.day) == (today.month, today.day)


def enrich_pet(pet: dict, today: date, due_soon_days: int, now: datetime | None = None) -> dict:
    """Copy of pet with computed care and summary fields for the card."""
    care = []
    for item in pet.get("care", []):
        due = next_due(item)
        care.append(
            {
                **item,
                "next_due": due.isoformat() if due else None,
                "days_left": (due - today).days if due else None,
                "status": item_status(item, today, due_soon_days),
                "progress": item_progress(item, today),
            }
        )
    shown = [c for c in care if c.get("show_on_card", True)]

    def urgency(c: dict) -> tuple:
        days = c["days_left"]
        if days is None:  # never done sorts first within overdue, last within ok
            days = -10**6 if c["status"] == "overdue" else 10**6
        return (STATUS_RANK[c["status"]], days)

    top = min(shown, key=urgency, default=None)
    meals = pet_meal_state(pet, now) if now is not None else {"next_meal": None, "missed": False}
    return {
        **pet,
        "weight_trend": weight_trend(pet.get("weights") or [], today),
        "weight_status": weight_status(pet),
        "next_meal": meals["next_meal"].isoformat() if meals["next_meal"] else None,
        "meal_missed": meals["missed"],
        "care": care,
        "age": age_years(pet.get("dob"), today),
        "birthday": _is_birthday(pet.get("dob"), today),
        "status": top["status"] if top else "ok",
        "progress": top["progress"] if top else 0.0,
        "days_left": top["days_left"] if top else None,
        "attention": [
            {"name": c["name"], "status": c["status"]}
            for c in sorted(shown, key=urgency)
            if c["status"] != "ok"
        ],
    }


def _opt_date(value):
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise vol.Invalid("expected a date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as err:
        raise vol.Invalid(f"invalid date: {value}") from err


def _req_date(value):
    if (out := _opt_date(value)) is None:
        raise vol.Invalid("date is required")
    return out


def _text(max_len: int, required: bool = False):
    if required:
        return vol.All(str, vol.Strip, vol.Length(min=1, max=max_len))
    return vol.All(vol.Any(None, str), lambda v: (v or "").strip(), vol.Length(max=max_len))


def _when(value):
    """Local appointment time, normalized to YYYY-MM-DDTHH:MM."""
    try:
        return datetime.fromisoformat(str(value)).strftime("%Y-%m-%dT%H:%M")
    except ValueError as err:
        raise vol.Invalid(f"invalid date/time: {value}") from err


_amount = vol.All(vol.Coerce(float), vol.Range(min=0, min_included=False, max=100000))
MEAL_TIME = vol.Match(r"^([01]\d|2[0-3]):[0-5]\d$", msg="meal time must be HH:MM")
OPT_ID = vol.Any(None, str)
ENTITY_ID = vol.Match(r"^[a-z0-9_]+\.[a-z0-9_]+$", msg="invalid entity id")

CARE_SCHEMA = vol.Schema(
    {
        vol.Optional("id"): vol.Any(None, str),
        vol.Required("name"): _text(50, required=True),
        vol.Optional("category", default="custom"): vol.In(CATEGORIES),
        vol.Optional("last_done", default=None): _opt_date,
        vol.Optional("interval", default=None): vol.Any(
            None,
            {
                vol.Required("n"): vol.All(vol.Coerce(int), vol.Range(min=1, max=1000)),
                vol.Required("unit"): vol.In(UNITS),
            },
        ),
        vol.Optional("show_on_card", default=True): bool,
        vol.Optional("notes", default=""): _text(500),
        vol.Optional("dose", default=""): _text(50),
        vol.Optional("history", default=list): vol.All(
            [
                vol.Schema(
                    {
                        vol.Required("date"): _req_date,
                        vol.Optional("dose", default=""): _text(50),
                        vol.Optional("by", default=""): _text(80),
                    },
                    extra=vol.REMOVE_EXTRA,
                )
            ],
            lambda entries: entries[-MAX_HISTORY:],
        ),
    },
    extra=vol.REMOVE_EXTRA,
)

PET_SCHEMA = vol.Schema(
    {
        vol.Optional("id"): vol.Any(None, str),
        vol.Required("name"): _text(50, required=True),
        vol.Required("species"): _text(30, required=True),
        vol.Optional("breed", default=""): _text(50),
        vol.Optional("color", default=""): _text(50),
        vol.Optional("sex", default="unknown"): vol.In(SEXES),
        vol.Optional("fixed", default=None): vol.Any(None, bool),
        vol.Optional("dob", default=None): _opt_date,
        vol.Optional("adoption_date", default=None): _opt_date,
        vol.Optional("microchip", default=""): _text(50),
        vol.Optional("notes", default=""): _text(2000),
        vol.Optional("accent_color", default=None): vol.Any(
            None, vol.Match(r"^#[0-9a-fA-F]{6}$", msg="color must be #rrggbb")
        ),
        vol.Optional("weights", default=list): [
            vol.Schema(
                {
                    vol.Required("date"): _req_date,
                    vol.Required("value"): vol.All(
                        vol.Coerce(float), vol.Range(min=0, min_included=False, max=1000)
                    ),
                },
                extra=vol.REMOVE_EXTRA,
            )
        ],
        vol.Optional("care", default=list): [CARE_SCHEMA],
        vol.Optional("linked_rows", default=list): [
            vol.Schema(
                {vol.Required("label"): _text(40, required=True), vol.Required("entity_id"): ENTITY_ID},
                extra=vol.REMOVE_EXTRA,
            )
        ],
        vol.Optional("feed_enabled", default=False): bool,
        vol.Optional("feeder_entity", default=None): vol.Any(None, "", ENTITY_ID),
        vol.Optional("meals", default=list): [
            vol.Schema(
                {
                    vol.Optional("id"): OPT_ID,
                    vol.Required("time"): MEAL_TIME,
                    vol.Optional("portion", default=None): vol.Any(None, "", _amount),
                },
                extra=vol.REMOVE_EXTRA,
            )
        ],
        vol.Optional("auto_feed", default=False): bool,
        vol.Optional("meal_grace_min", default=DEFAULT_MEAL_GRACE_MIN): vol.All(
            vol.Coerce(int), vol.Range(min=5, max=720)
        ),
        vol.Optional("food_id", default=None): vol.Any(None, "", str),
        vol.Optional("weight_min", default=None): vol.Any(None, "", _amount),
        vol.Optional("weight_max", default=None): vol.Any(None, "", _amount),
        vol.Optional("vet_id", default=None): vol.Any(None, "", str),
        vol.Optional("appointments", default=list): [
            vol.Schema(
                {
                    vol.Optional("id"): OPT_ID,
                    vol.Required("when"): _when,
                    vol.Optional("reason", default=""): _text(100),
                    vol.Optional("notes", default=""): _text(500),
                },
                extra=vol.REMOVE_EXTRA,
            )
        ],
        vol.Optional("location_entity", default=None): vol.Any(None, "", ENTITY_ID),
    },
    extra=vol.REMOVE_EXTRA,
)

def clean_pet(pet: dict) -> dict:
    """Validate a pet and turn blank optional numbers into None."""
    pet = PET_SCHEMA(pet)
    pet["food_id"] = pet["food_id"] or None
    for key in ("weight_min", "weight_max"):
        if pet[key] == "":
            pet[key] = None
    for meal in pet["meals"]:
        if meal["portion"] == "":
            meal["portion"] = None
    if pet["weight_min"] is not None and pet["weight_max"] is not None and pet["weight_min"] > pet["weight_max"]:
        raise vol.Invalid("weight goal minimum is above the maximum")
    return pet


FOOD_SCHEMA = vol.Schema(
    {
        vol.Optional("id"): OPT_ID,
        vol.Required("name"): _text(60, required=True),
        vol.Optional("stock", default=None): vol.Any(
            None, vol.All(vol.Coerce(float), vol.Range(min=0, max=1000000))
        ),
        vol.Optional("unit", default="g"): _text(20),
    },
    extra=vol.REMOVE_EXTRA,
)

VET_SCHEMA = vol.Schema(
    {
        vol.Optional("id"): OPT_ID,
        vol.Required("name"): _text(80, required=True),
        vol.Optional("phone", default=""): _text(40),
        vol.Optional("address", default=""): _text(200),
        vol.Optional("notes", default=""): _text(500),
    },
    extra=vol.REMOVE_EXTRA,
)
