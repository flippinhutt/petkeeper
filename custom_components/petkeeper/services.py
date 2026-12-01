"""PetKeeper actions: mark_done, feed, log_weight."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.const import ATTR_ENTITY_ID, UnitOfMass
from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import MassConverter

from .const import DOMAIN
from .models import MAX_HISTORY, nearest_meal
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
ADD_FOOD_SCHEMA = vol.Schema(
    {
        vol.Exclusive("pet", "target"): cv.string,
        vol.Exclusive("food", "target"): cv.string,
        vol.Required("amount"): vol.All(vol.Coerce(float), vol.Range(min=-100000, max=100000)),
    }
)
LOG_WEIGHT_SCHEMA = vol.Schema(
    {
        vol.Required("pet"): cv.string,
        vol.Required("weight"): vol.All(vol.Coerce(float), vol.Range(min=0, min_included=False)),
        vol.Optional("unit"): vol.In([UnitOfMass.KILOGRAMS, UnitOfMass.POUNDS]),
        vol.Optional("date"): cv.date,
    }
)


async def async_user_name(hass: HomeAssistant, context: Context | None) -> str:
    """Name of the HA user behind a call, or "" for automations."""
    if context and context.user_id and (user := await hass.auth.async_get_user(context.user_id)):
        return user.name or ""
    return ""


async def async_feed(hass: HomeAssistant, store: PetData, pet: dict, by: str = "") -> None:
    """Press the pet's feeder (if any), record last_fed and take the meal's portion from stock."""
    if feeder := pet.get("feeder_entity"):
        domain = feeder.split(".")[0]
        if domain in ("button", "input_button"):
            await hass.services.async_call(domain, "press", {ATTR_ENTITY_ID: feeder}, blocking=True)
        else:
            await hass.services.async_call(
                "homeassistant", "turn_on", {ATTR_ENTITY_ID: feeder}, blocking=True
            )
    pet["last_fed"] = dt_util.utcnow().isoformat()
    pet["last_fed_by"] = by
    meal = nearest_meal(pet.get("meals") or [], dt_util.now())
    food = store.food(pet.get("food_id") or "")
    if food and food.get("stock") is not None and meal and meal.get("portion"):
        food["stock"] = round(max(0.0, food["stock"] - meal["portion"]), 2)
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
        by = await async_user_name(hass, call.context)
        for care in targets:
            care["last_done"] = done
            dose = call.data.get("dose", care.get("dose", ""))
            care["history"] = [*care.get("history", []), {"date": done, "dose": dose, "by": by}][-MAX_HISTORY:]
        await store.async_save()

    async def feed(call: ServiceCall) -> None:
        store = data()
        await async_feed(
            hass, store, pet(store, call.data["pet"]), await async_user_name(hass, call.context)
        )

    async def add_food(call: ServiceCall) -> None:
        store = data()
        if "food" in call.data:
            food = store.find_food(call.data["food"])
        elif "pet" in call.data:
            food = store.food(pet(store, call.data["pet"]).get("food_id") or "")
        else:
            raise ServiceValidationError("Give pet or food")
        if food is None:
            raise ServiceValidationError("No such food (or the pet has no food set)")
        food["stock"] = round(max(0.0, (food.get("stock") or 0) + call.data["amount"]), 2)
        await store.async_save()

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
    hass.services.async_register(DOMAIN, "add_food", add_food, ADD_FOOD_SCHEMA)
