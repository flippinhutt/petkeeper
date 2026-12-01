"""Pet sensors: age, weight, last fed, care due dates."""

from __future__ import annotations

from datetime import date, datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfMass, UnitOfTime
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import PetKeeperConfigEntry
from .entity import CareEntity, FoodEntity, PetEntity, async_sync_entities
from .models import (
    age_years,
    food_days_left,
    item_status,
    next_due,
    pet_meal_state,
    weight_status,
    weight_trend,
)
from .store import PetData


async def async_setup_entry(
    hass: HomeAssistant, entry: PetKeeperConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    def build(data: PetData, pet: dict):
        yield AgeSensor(data, pet, "age")
        yield WeightSensor(data, pet, "weight")
        yield LastFedSensor(data, pet, "last_fed")
        for care in pet["care"]:
            yield CareDueSensor(data, pet, care, "due")
        if pet.get("meals"):
            yield NextMealSensor(data, pet, "next_meal")
        if pet.get("location_entity"):
            yield LocationSensor(data, pet, "location")

    def shared(data: PetData):
        for food in data.foods:
            yield FoodLeftSensor(data, food, "food_left")
            yield FoodDaysLeftSensor(data, food, "food_days_left")

    async_sync_entities(
        hass, entry, entry.runtime_data, async_add_entities, build, "sensor", shared
    )


class AgeSensor(PetEntity, SensorEntity):
    _attr_translation_key = "age"
    _attr_icon = "mdi:cake-variant"
    _attr_native_unit_of_measurement = UnitOfTime.YEARS

    @property
    def native_value(self) -> float | None:
        return age_years(self.pet.get("dob"), dt_util.now().date())

    @property
    def extra_state_attributes(self) -> dict:
        return {"dob": self.pet.get("dob"), "adoption_date": self.pet.get("adoption_date")}


class WeightSensor(PetEntity, SensorEntity):
    _attr_translation_key = "weight"
    _attr_device_class = SensorDeviceClass.WEIGHT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS
    _attr_suggested_display_precision = 1

    @property
    def native_value(self) -> float | None:
        weights = self.pet.get("weights")
        return weights[-1]["value"] if weights else None

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "trend_30d_kg": weight_trend(self.pet.get("weights") or [], dt_util.now().date()),
            "goal_min_kg": self.pet.get("weight_min"),
            "goal_max_kg": self.pet.get("weight_max"),
            "goal_status": weight_status(self.pet),
        }


class LastFedSensor(PetEntity, SensorEntity):
    _attr_translation_key = "last_fed"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:food-drumstick"

    @property
    def native_value(self) -> datetime | None:
        fed = self.pet.get("last_fed")
        return dt_util.parse_datetime(fed) if fed else None

    @property
    def extra_state_attributes(self) -> dict:
        return {"by": self.pet.get("last_fed_by") or None}


class CareDueSensor(CareEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DATE
    _attr_icon = "mdi:calendar-check"

    @property
    def native_value(self) -> date | None:
        return next_due(self.care) if self.care else None

    @property
    def extra_state_attributes(self) -> dict:
        care = self.care
        if not care:
            return {}
        return {
            "pet": self.pet.get("name"),
            "last_done": care.get("last_done"),
            "interval": care.get("interval"),
            "category": care.get("category"),
            "dose": care.get("dose") or None,
            "status": item_status(care, dt_util.now().date(), self._data.due_soon_days),
        }


class NextMealSensor(PetEntity, SensorEntity):
    _attr_translation_key = "next_meal"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:bowl-mix"

    @property
    def native_value(self) -> datetime | None:
        return pet_meal_state(self.pet, dt_util.now())["next_meal"]


class LocationSensor(PetEntity, SensorEntity):
    """Mirrors the state of the entity linked as the pet's location."""

    _attr_translation_key = "location"
    _attr_icon = "mdi:map-marker"
    _tracked: str | None = None
    _untrack = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._track()
        self.async_on_remove(lambda: self._untrack and self._untrack())

    @callback
    def _track(self) -> None:
        if self._untrack:
            self._untrack()
        self._tracked = self.pet.get("location_entity")
        self._untrack = (
            async_track_state_change_event(self.hass, [self._tracked], self._linked_changed)
            if self._tracked
            else None
        )

    @callback
    def _linked_changed(self, event: Event[EventStateChangedData]) -> None:
        self.async_write_ha_state()

    @callback
    def _handle_change(self) -> None:
        if self.available and self.pet.get("location_entity") != self._tracked:
            self._track()
        super()._handle_change()

    @property
    def native_value(self) -> str | None:
        state = self.hass.states.get(self._tracked) if self._tracked else None
        if state is None or state.state in ("unknown", "unavailable"):
            return None
        return {"home": "Home", "not_home": "Away"}.get(state.state, state.state)

    @property
    def extra_state_attributes(self) -> dict:
        return {"source": self._tracked}


class FoodLeftSensor(FoodEntity, SensorEntity):
    _attr_icon = "mdi:food-variant"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        return self.food.get("stock")

    @property
    def native_unit_of_measurement(self) -> str | None:
        return self.food.get("unit") or None

    @property
    def extra_state_attributes(self) -> dict:
        return {"pets": [p["name"] for p in self._data.pets if p.get("food_id") == self._food_id]}


class FoodDaysLeftSensor(FoodEntity, SensorEntity):
    _attr_icon = "mdi:calendar-end"
    _attr_native_unit_of_measurement = UnitOfTime.DAYS

    @property
    def native_value(self) -> float | None:
        return food_days_left(self.food, self._data.pets)
