"""Test helpers."""

import copy

from homeassistant.config_entries import SOURCE_USER

from custom_components.petkeeper.const import DOMAIN, STORAGE_KEY

THOR = {
    "id": "aaaaaaaaaaaa",
    "name": "Thor",
    "species": "Dog",
    "breed": "Mix",
    "dob": "2022-11-20",
    "photo": None,
    "photo_updated": None,
    "last_fed": None,
    "weights": [{"date": "2026-11-01", "value": 5.2}],
    "care": [
        {
            "id": "cccccccccccc",
            "name": "Nexgard",
            "category": "med",
            "last_done": "2026-11-01",
            "interval": {"n": 1, "unit": "months"},
            "show_on_card": True,
            "notes": "",
        }
    ],
    "linked_rows": [],
    "feed_enabled": False,
    "feeder_entity": None,
}


def thor(**changes) -> dict:
    """Deep copy of THOR with changes."""
    return {**copy.deepcopy(THOR), **changes}


async def setup(hass, hass_storage, freezer, pets=None, freeze=True, foods=None):
    """Freeze to 2026-11-20 12:00 Pacific and set up PetKeeper with Thor."""
    await hass.config.async_set_time_zone("America/Los_Angeles")
    if freeze:  # off for websocket tests: auth tokens must not be issued in the future
        freezer.move_to("2026-11-20 20:00:00+00:00")
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "minor_version": 1,
        "key": STORAGE_KEY,
        "data": {
            "pets": pets if pets is not None else [thor()],
            "custom_species": [],
            "foods": foods or [],
        },
    }
    await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    await hass.async_block_till_done()
    return hass.config_entries.async_entries(DOMAIN)[0].runtime_data
