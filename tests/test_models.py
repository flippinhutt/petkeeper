"""Pure logic tests."""

from datetime import date

import pytest
import voluptuous as vol

from custom_components.petkeeper import models as m

TODAY = date(2026, 11, 20)


def item(last_done=None, n=None, unit=None, **kw):
    return {
        "id": "a1",
        "name": "Nexgard",
        "category": "med",
        "last_done": last_done,
        "interval": {"n": n, "unit": unit} if n else None,
        "show_on_card": True,
        **kw,
    }


@pytest.mark.parametrize(
    ("start", "n", "unit", "expected"),
    [
        (date(2026, 1, 31), 1, "months", date(2026, 2, 28)),
        (date(2028, 1, 31), 1, "months", date(2028, 2, 29)),
        (date(2028, 2, 29), 1, "years", date(2029, 2, 28)),
        (date(2026, 11, 30), 3, "months", date(2027, 2, 28)),
        (date(2026, 11, 20), 2, "weeks", date(2026, 12, 4)),
        (date(2026, 11, 20), 10, "days", date(2026, 11, 30)),
    ],
)
def test_add_interval(start, n, unit, expected):
    assert m.add_interval(start, n, unit) == expected


def test_status():
    assert m.item_status(item("2026-10-25", 1, "months"), TODAY, 7) == "due_soon"
    assert m.item_status(item("2026-11-01", 1, "months"), TODAY, 7) == "ok"
    assert m.item_status(item("2026-11-10", 1, "months"), TODAY, 7) == "ok"
    assert m.item_status(item("2026-10-01", 1, "months"), TODAY, 7) == "overdue"
    assert m.item_status(item("2026-10-20", 1, "months"), TODAY, 7) == "due_soon"  # due today
    assert m.item_status(item(None, 1, "months"), TODAY, 7) == "overdue"
    assert m.item_status(item(None), TODAY, 7) == "ok"
    assert m.item_status(item("2026-01-01"), TODAY, 7) == "ok"
    assert m.next_due(item("2026-01-01")) is None


def test_progress():
    assert m.item_progress(item("2026-11-01", 30, "days"), TODAY) == pytest.approx(19 / 30)
    assert m.item_progress(item("2026-01-01", 30, "days"), TODAY) == 1.0
    assert m.item_progress(item(None, 30, "days"), TODAY) == 1.0
    assert m.item_progress(item(None), TODAY) == 0.0


def test_age():
    assert m.age_years("2022-11-20", TODAY) == 4.0
    assert m.age_years(None, TODAY) is None


def test_enrich_picks_most_urgent_shown_item():
    pet = {
        "id": "p1",
        "name": "Thor",
        "dob": "2022-11-20",
        "care": [
            item("2026-11-10", 1, "months", id="ok1", name="Bath"),
            item("2026-10-25", 1, "months", id="soon", name="Nexgard"),
            item(None, 1, "years", id="hidden", name="Rabies", show_on_card=False),
        ],
    }
    out = m.enrich_pet(pet, TODAY, 7)
    assert out["status"] == "due_soon"
    assert out["days_left"] == 5
    assert out["progress"] == pytest.approx(26 / 31)
    assert out["attention"] == [{"name": "Nexgard", "status": "due_soon"}]
    assert out["age"] == 4.0
    assert out["birthday"] is True
    assert out["care"][2]["status"] == "overdue"
    assert out["care"][1]["next_due"] == "2026-11-25"
    assert "status" not in pet  # input untouched


def test_enrich_no_care():
    out = m.enrich_pet({"id": "p", "name": "Fish", "care": []}, TODAY, 7)
    assert out["status"] == "ok"
    assert out["days_left"] is None
    assert out["attention"] == []
    assert out["birthday"] is False


def test_default_care():
    assert [c["name"] for c in m.default_care("Dog")] == [
        "Nail Trim", "Bath", "Flea/Tick", "Heartworm", "Rabies", "DHPP",
    ]
    assert [c["name"] for c in m.default_care("Cat")] == ["Nail Trim", "Flea", "Rabies", "FVRCP"]
    assert [c["name"] for c in m.default_care("Ferret")] == ["Nail Trim"]
    assert m.default_care("Cat")[0]["interval"] == {"n": 3, "unit": "weeks"}


def test_schema_strips_computed_and_server_fields():
    out = m.PET_SCHEMA(
        {
            "name": " Thor ",
            "species": "Dog",
            "status": "ok",
            "photo": "x.jpg",
            "last_fed": "2026-01-01T00:00:00",
            "care": [{"name": "Bath", "status": "ok", "next_due": "2026-01-01"}],
            "weights": [{"date": "2026-11-01", "value": "5.2"}],
        }
    )
    assert out["name"] == "Thor"
    assert "status" not in out and "photo" not in out and "last_fed" not in out
    assert "status" not in out["care"][0] and "next_due" not in out["care"][0]
    assert out["weights"] == [{"date": "2026-11-01", "value": 5.2}]


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "", "species": "Dog"},
        {"name": "   ", "species": "Dog"},
        {"name": "Thor", "species": "Dog", "accent_color": "red"},
        {"name": "Thor", "species": "Dog", "dob": "2026-13-01"},
        {"name": "Thor", "species": "Dog", "weights": [{"date": "2026-01-01", "value": -1}]},
        {"name": "Thor", "species": "Dog", "feeder_entity": "not an entity"},
    ],
)
def test_schema_rejects(bad):
    with pytest.raises(vol.Invalid):
        m.PET_SCHEMA(bad)


from datetime import datetime, timezone  # noqa: E402

NOW = datetime(2026, 11, 20, 8, 30, tzinfo=timezone.utc)
MEALS = [{"time": "18:00"}, {"time": "07:00"}]


def test_meal_state():
    fed_early = datetime(2026, 11, 20, 6, 15, tzinfo=timezone.utc)
    assert m.meal_state(MEALS, None, NOW) == {"next_meal": NOW.replace(hour=18, minute=0), "missed": True}
    assert m.meal_state(MEALS, fed_early, NOW)["missed"] is False  # fed within 60 min before
    at_745 = NOW.replace(hour=7, minute=45)
    assert m.meal_state(MEALS, None, at_745)["missed"] is False  # still inside grace
    late = NOW.replace(hour=23)
    assert m.meal_state(MEALS, None, late)["next_meal"] == datetime(2026, 11, 21, 7, 0, tzinfo=timezone.utc)
    early = NOW.replace(hour=5)
    assert m.meal_state(MEALS, None, early) == {"next_meal": NOW.replace(hour=7, minute=0), "missed": False}
    assert m.meal_state([], None, NOW) == {"next_meal": None, "missed": False}


def test_enrich_meals():
    out = m.enrich_pet({"id": "p", "name": "Rex", "care": [], "meals": MEALS, "last_fed": None}, TODAY, 7, NOW)
    assert out["meal_missed"] is True
    assert out["next_meal"] == "2026-11-20T18:00:00+00:00"


def test_schema_new_fields():
    out = m.PET_SCHEMA(
        {
            "name": "Rex",
            "species": "Dog",
            "meals": [{"time": "07:00"}],
            "appointments": [{"when": "2026-12-01T09:30:00", "reason": "Checkup"}],
            "location_entity": "device_tracker.rex",
            "care": [{"name": "Apoquel", "dose": "16 mg", "history": [{"date": "2026-11-01", "dose": "16 mg"}] * 60}],
        }
    )
    assert out["appointments"][0]["when"] == "2026-12-01T09:30"
    assert len(out["care"][0]["history"]) == m.MAX_HISTORY
    assert out["auto_feed"] is False and out["vet_id"] is None
    for bad in ({"meals": [{"time": "25:00"}]}, {"appointments": [{"when": "soon"}]}):
        with pytest.raises(vol.Invalid):
            m.PET_SCHEMA({"name": "Rex", "species": "Dog", **bad})
    assert m.VET_SCHEMA({"name": " Dr X ", "phone": "555"})["name"] == "Dr X"


def test_meal_grace_per_pet():
    pet = {"meals": [{"time": "07:00"}], "last_fed": None, "meal_grace_min": 120}
    assert m.pet_meal_state(pet, NOW)["missed"] is False  # 08:30, grace runs to 09:00
    assert m.pet_meal_state({**pet, "meal_grace_min": 60}, NOW)["missed"] is True


def test_nearest_meal_and_food():
    meals = [{"time": "07:00", "portion": 100}, {"time": "18:00", "portion": 150}]
    assert m.nearest_meal(meals, NOW)["time"] == "07:00"
    assert m.nearest_meal(meals, NOW.replace(hour=23, minute=50))["time"] == "18:00"
    assert m.nearest_meal([{"time": "00:30"}, {"time": "12:00"}], NOW.replace(hour=23, minute=50))["time"] == "00:30"
    food = {"id": "f", "stock": 1000}
    pets = [{"food_id": "f", "meals": meals}, {"food_id": "f", "meals": meals}, {"food_id": "x", "meals": meals}]
    assert m.food_days_left(food, pets) == 2.0  # two pets share it
    assert m.food_days_left({**food, "stock": None}, pets) is None
    assert m.food_days_left(food, [{"food_id": "f", "meals": [{"time": "07:00"}]}]) is None
    assert m.food_days_left(None, pets) is None


def test_weight_trend_and_status():
    weights = [
        {"date": "2026-09-01", "value": 30.0},
        {"date": "2026-10-15", "value": 30.4},
        {"date": "2026-11-18", "value": 31.2},
    ]
    assert m.weight_trend(weights, TODAY) == pytest.approx(0.8)  # vs 2026-10-15 (on/before 10-21)
    assert m.weight_trend(weights[-1:], TODAY) is None
    pet = {"weights": weights, "weight_min": 28, "weight_max": 31}
    assert m.weight_status(pet) == "high"
    assert m.weight_status({**pet, "weight_max": None}) == "ok"
    assert m.weight_status({"weights": weights}) is None


def test_clean_pet_numbers():
    out = m.clean_pet({"name": "Rex", "species": "Dog", "food_id": "", "weight_min": "4.5",
                       "meals": [{"time": "07:00", "portion": ""}]})
    assert out["food_id"] is None and out["weight_min"] == 4.5 and out["meals"][0]["portion"] is None
    assert out["meal_grace_min"] == 60
    with pytest.raises(vol.Invalid):
        m.clean_pet({"name": "Rex", "species": "Dog", "weight_min": 10, "weight_max": 5})
