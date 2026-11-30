"""Pet sensors: age, weight, last fed, care due dates."""

from __future__ import annotations

from datetime import date, datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfMass, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import PetKeeperConfigEntry
from .entity import CareEntity, PetEntity, async_sync_entities
from .models import age_years, item_status, next_due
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

    async_sync_entities(hass, entry, entry.runtime_data, async_add_entities, build, "sensor")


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


class LastFedSensor(PetEntity, SensorEntity):
    _attr_translation_key = "last_fed"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:food-drumstick"

    @property
    def native_value(self) -> datetime | None:
        fed = self.pet.get("last_fed")
        return dt_util.parse_datetime(fed) if fed else None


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
            "status": item_status(care, dt_util.now().date(), self._data.due_soon_days),
        }
