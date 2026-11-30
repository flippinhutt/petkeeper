"""Pet data shapes and pure due-date logic. Pets are plain dicts."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from uuid import uuid4

import voluptuous as vol

BUILTIN_SPECIES = ["Dog", "Cat", "Rabbit", "Bird", "Fish", "Reptile"]
CATEGORIES = ["vaccine", "grooming", "med", "custom"]
UNITS = ["days", "weeks", "months", "years"]
SEXES = ["male", "female", "unknown"]
STATUS_RANK = {"overdue": 0, "due_soon": 1, "ok": 2}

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


def _is_birthday(dob: str | None, today: date) -> bool:
    if not dob:
        return False
    born = date.fromisoformat(dob)
    return (born.month, born.day) == (today.month, today.day)


def enrich_pet(pet: dict, today: date, due_soon_days: int) -> dict:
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
    return {
        **pet,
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
    },
    extra=vol.REMOVE_EXTRA,
)
