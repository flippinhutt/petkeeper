"""PetKeeper actions: mark_done, feed, log_weight."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.const import ATTR_ENTITY_ID, UnitOfMass
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import MassConverter

from .const import DOMAIN
from .models import MAX_HISTORY
from .store import PetData, loaded_data

MARK_DONE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_ENTITY_ID): cv.entity_ids,
        vol.Optional("pet"): cv.string,
        vol.Optional("care_item"): cv.string,
        vol.Optional("date"): cv.date,
        vol.Optional("dose"): vol.All(cv.string, vol.Length(max=50)),
    }
)
FEED_SCHEMA = vol.Schema({vol.Required("pet"): cv.string})
LOG_WEIGHT_SCHEMA = vol.Schema(
    {
        vol.Required("pet"): cv.string,
        vol.Required("weight"): vol.All(vol.Coerce(float), vol.Range(min=0, min_included=False)),
        vol.Optional("unit"): vol.In([UnitOfMass.KILOGRAMS, UnitOfMass.POUNDS]),
        vol.Optional("date"): cv.date,
    }
)


async def async_feed(hass: HomeAssistant, store: PetData, pet: dict) -> None:
    """Press the pet's feeder (if any) and record last_fed."""
    if feeder := pet.get("feeder_entity"):
        domain = feeder.split(".")[0]
        if domain in ("button", "input_button"):
            await hass.services.async_call(domain, "press", {ATTR_ENTITY_ID: feeder}, blocking=True)
        else:
            await hass.services.async_call(
                "homeassistant", "turn_on", {ATTR_ENTITY_ID: feeder}, blocking=True
            )
    pet["last_fed"] = dt_util.utcnow().isoformat()
    await store.async_save()


def async_register_services(hass: HomeAssistant) -> None:
    """Register PetKeeper actions."""

    def data() -> PetData:
        if (loaded := loaded_data(hass)) is None:
            raise ServiceValidationError("PetKeeper is not loaded")
        return loaded

    def pet(store: PetData, ref: str) -> dict:
        if (found := store.find_pet(ref)) is None:
            raise ServiceValidationError(f"Unknown pet: {ref}")
        return found

    async def mark_done(call: ServiceCall) -> None:
        store = data()
        targets: list[dict] = []
        if entity_ids := call.data.get(ATTR_ENTITY_ID):
            registry = er.async_get(hass)
            for entity_id in entity_ids:
                entry = registry.async_get(entity_id)
                if entry is None or entry.platform != DOMAIN or entry.unique_id.count("_") != 2:
                    raise ServiceValidationError(f"{entity_id} is not a PetKeeper care entity")
                pet_id, care_id, _ = entry.unique_id.split("_")
                care = store.find_care(pet(store, pet_id), care_id)
                if care is None:
                    raise ServiceValidationError(f"{entity_id} has no care item")
                targets.append(care)
        elif "pet" in call.data and "care_item" in call.data:
            care = store.find_care(pet(store, call.data["pet"]), call.data["care_item"])
            if care is None:
                raise ServiceValidationError(f"Unknown care item: {call.data['care_item']}")
            targets.append(care)
        else:
            raise ServiceValidationError("Give entity_id, or pet and care_item")

        done = (call.data.get("date") or dt_util.now().date()).isoformat()
        for care in targets:
            care["last_done"] = done
            dose = call.data.get("dose", care.get("dose", ""))
            care["history"] = [*care.get("history", []), {"date": done, "dose": dose}][-MAX_HISTORY:]
        await store.async_save()

    async def feed(call: ServiceCall) -> None:
        store = data()
        await async_feed(hass, store, pet(store, call.data["pet"]))

    async def log_weight(call: ServiceCall) -> None:
        store = data()
        found = pet(store, call.data["pet"])
        unit = call.data.get("unit") or hass.config.units.mass_unit
        kg = round(MassConverter.convert(call.data["weight"], unit, UnitOfMass.KILOGRAMS), 3)
        day = (call.data.get("date") or dt_util.now().date()).isoformat()
        weights = [w for w in found["weights"] if w["date"] != day]
        weights.append({"date": day, "value": kg})
        found["weights"] = sorted(weights, key=lambda w: w["date"])
        await store.async_save()

    hass.services.async_register(DOMAIN, "mark_done", mark_done, MARK_DONE_SCHEMA)
    hass.services.async_register(DOMAIN, "feed", feed, FEED_SCHEMA)
    hass.services.async_register(DOMAIN, "log_weight", log_weight, LOG_WEIGHT_SCHEMA)
