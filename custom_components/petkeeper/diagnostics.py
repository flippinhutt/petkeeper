"""Diagnostics download for PetKeeper."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import PetKeeperConfigEntry
from .models import enrich_pet

TO_REDACT = {
    "name", "microchip", "notes", "photo", "breed", "color", "dob", "adoption_date", "label",
    "phone", "address", "reason", "location_entity", "feeder_entity",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: PetKeeperConfigEntry
) -> dict[str, Any]:
    data = entry.runtime_data
    now = dt_util.now()
    return {
        "options": dict(entry.options),
        "due_soon_days": data.due_soon_days,
        "custom_species": data.custom_species,
        "vets": async_redact_data(data.vets, TO_REDACT),
        "foods": data.foods,
        "pets": [
            async_redact_data(enrich_pet(pet, now.date(), data.due_soon_days, now), TO_REDACT)
            for pet in data.pets
        ],
    }
