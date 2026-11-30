"""PetKeeper: pet profiles, care reminders and weight for Home Assistant."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import CARD_URL, CONF_DUE_SOON_DAYS, DEFAULT_DUE_SOON_DAYS, DOMAIN
from .models import meal_state
from .services import async_feed, async_register_services
from .store import PetData
from .websocket import async_register_websocket

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.IMAGE, Platform.CALENDAR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type PetKeeperConfigEntry = ConfigEntry[PetData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve and auto-load the card."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(Path(__file__).parent / "www" / "petkeeper-card.js"), False)]
    )
    if "frontend" in hass.config.components:
        from homeassistant.components.frontend import add_extra_js_url  # noqa: PLC0415

        version = (await async_get_integration(hass, DOMAIN)).version
        add_extra_js_url(hass, f"{CARD_URL}?v={version}")
    async_register_services(hass)
    async_register_websocket(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: PetKeeperConfigEntry) -> bool:
    data = PetData(hass, entry.options.get(CONF_DUE_SOON_DAYS, DEFAULT_DUE_SOON_DAYS))
    await data.async_load()
    entry.runtime_data = data

    @callback
    def _midnight(now: datetime) -> None:
        data.notify()  # due/overdue states depend on today's date

    entry.async_on_unload(async_track_time_change(hass, _midnight, hour=0, minute=0, second=5))
    entry.async_on_unload(async_track_time_change(hass, _meal_ticker(hass, data), second=0))
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _meal_states(data: PetData, now: datetime) -> tuple:
    return tuple(
        (
            pet["id"],
            *meal_state(
                pet.get("meals") or [],
                dt_util.parse_datetime(pet["last_fed"]) if pet.get("last_fed") else None,
                now,
            ).values(),
        )
        for pet in data.pets
    )


def _meal_ticker(hass: HomeAssistant, data: PetData):
    """Every minute: auto-feed at meal times, and refresh entities when a meal state changes."""
    last = _meal_states(data, dt_util.now())
    fed: set[tuple] = set()

    @callback
    def tick(_: datetime) -> None:
        nonlocal last
        now = dt_util.now()
        hhmm = now.strftime("%H:%M")
        fed.difference_update({k for k in fed if k[0] != now.date()})
        for pet in data.pets:
            if not (pet.get("auto_feed") and pet.get("feeder_entity")):
                continue
            for meal in pet.get("meals") or []:
                key = (now.date(), pet["id"], meal["id"])
                if meal["time"] == hhmm and key not in fed:
                    fed.add(key)
                    hass.async_create_task(async_feed(hass, data, pet), eager_start=False)
        if (states := _meal_states(data, now)) != last:
            last = states
            data.notify()

    return tick


async def _async_options_updated(hass: HomeAssistant, entry: PetKeeperConfigEntry) -> None:
    entry.runtime_data.due_soon_days = entry.options.get(CONF_DUE_SOON_DAYS, DEFAULT_DUE_SOON_DAYS)
    entry.runtime_data.notify()


async def async_unload_entry(hass: HomeAssistant, entry: PetKeeperConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
