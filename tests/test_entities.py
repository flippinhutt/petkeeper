"""Entity tests."""

from datetime import datetime

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .common import THOR, setup, thor


async def test_states(hass, hass_storage, freezer):
    await setup(hass, hass_storage, freezer)
    assert hass.states.get("sensor.thor_age").state == "4.0"
    assert hass.states.get("sensor.thor_weight").state == "5.2"
    assert hass.states.get("sensor.thor_last_fed").state == "unknown"
    due = hass.states.get("sensor.thor_nexgard_due")
    assert due.state == "2026-12-01"
    assert due.attributes["status"] == "ok"
    assert due.attributes["category"] == "med"
    assert hass.states.get("binary_sensor.thor_nexgard_overdue").state == "off"
    assert hass.states.get("image.thor_photo") is not None


async def test_add_and_remove_care_item(hass, hass_storage, freezer):
    data = await setup(hass, hass_storage, freezer)
    rabies = {"name": "Rabies", "interval": {"n": 1, "unit": "years"}}
    data.upsert_pet(thor(care=[*THOR["care"], rabies]))
    await data.async_save()
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.thor_rabies_overdue").state == "on"
    assert hass.states.get("sensor.thor_rabies_due").state == "unknown"

    data.upsert_pet(thor())
    await data.async_save()
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.thor_rabies_overdue") is None
    assert er.async_get(hass).async_get("binary_sensor.thor_rabies_overdue") is None
    assert hass.states.get("binary_sensor.thor_nexgard_overdue") is not None


async def test_midnight_flips_overdue(hass, hass_storage, freezer):
    await setup(hass, hass_storage, freezer)
    freezer.move_to(datetime(2026, 12, 2, 0, 0, 5, tzinfo=dt_util.get_default_time_zone()))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.thor_nexgard_overdue").state == "on"


async def test_renamed_care_item_updates_name(hass, hass_storage, freezer):
    data = await setup(hass, hass_storage, freezer)
    assert hass.states.get("sensor.thor_nexgard_due").attributes["friendly_name"] == "Thor Nexgard due"
    care = [{**THOR["care"][0], "name": "Simparica"}]
    data.upsert_pet(thor(care=care))
    await data.async_save()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.thor_nexgard_due").attributes["friendly_name"] == "Thor Simparica due"
    assert hass.states.get("binary_sensor.thor_nexgard_overdue").attributes["friendly_name"] == "Thor Simparica overdue"
