"""Care overdue binary sensors."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import PetKeeperConfigEntry
from .entity import CareEntity, PetEntity, async_sync_entities
from .models import item_status, pet_meal_state, weight_status
from .store import PetData


async def async_setup_entry(
    hass: HomeAssistant, entry: PetKeeperConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    def build(data: PetData, pet: dict):
        for care in pet["care"]:
            yield CareOverdueSensor(data, pet, care, "overdue")
        if pet.get("meals"):
            yield MealMissedSensor(data, pet, "meal_missed")
        if pet.get("weight_min") is not None or pet.get("weight_max") is not None:
            yield WeightOutOfRangeSensor(data, pet, "weight_out_of_range")

    async_sync_entities(hass, entry, entry.runtime_data, async_add_entities, build, "binary_sensor")


class CareOverdueSensor(CareEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool:
        return (
            bool(self.care)
            and item_status(self.care, dt_util.now().date(), self._data.due_soon_days) == "overdue"
        )


class MealMissedSensor(PetEntity, BinarySensorEntity):
    _attr_translation_key = "meal_missed"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool:
        return pet_meal_state(self.pet, dt_util.now())["missed"]


class WeightOutOfRangeSensor(PetEntity, BinarySensorEntity):
    _attr_translation_key = "weight_out_of_range"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool:
        return weight_status(self.pet) in ("low", "high")
