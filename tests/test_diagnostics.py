"""Diagnostics tests."""

from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from custom_components.petkeeper.const import DOMAIN

from .common import setup, thor


async def test_diagnostics_redacts_personal_fields(hass, hass_storage, freezer, hass_client):
    await setup(hass, hass_storage, freezer, [thor(microchip="985112003456789", notes="vet: Dr X")], freeze=False)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    diag = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    pet = diag["pets"][0]
    assert pet["microchip"] == "**REDACTED**"
    assert pet["notes"] == "**REDACTED**"
    assert pet["name"] == "**REDACTED**"
    assert pet["care"][0]["name"] == "**REDACTED**"
    assert pet["care"][0]["next_due"] == "2026-12-01"
    assert pet["species"] == "Dog"
    assert diag["due_soon_days"] == 7
    entry.runtime_data.upsert_vet({"name": "Valley Vet", "phone": "555", "address": "1 Main"})
    diag = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert diag["vets"][0]["phone"] == "**REDACTED**"
    assert diag["vets"][0]["address"] == "**REDACTED**"
