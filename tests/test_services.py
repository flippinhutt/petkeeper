"""Action tests."""

import pytest

from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.petkeeper.const import DOMAIN

from .common import setup, thor


async def call(hass, service, data):
    await hass.services.async_call(DOMAIN, service, data, blocking=True)
    await hass.async_block_till_done()


async def test_mark_done_by_entity(hass, hass_storage, freezer):
    await setup(hass, hass_storage, freezer)
    await call(hass, "mark_done", {"entity_id": "sensor.thor_nexgard_due", "date": "2026-11-15"})
    assert hass.states.get("sensor.thor_nexgard_due").state == "2026-12-15"


async def test_mark_done_by_names_defaults_today(hass, hass_storage, freezer):
    await setup(hass, hass_storage, freezer)
    await call(hass, "mark_done", {"pet": "thor", "care_item": "NEXGARD"})
    assert hass.states.get("sensor.thor_nexgard_due").state == "2026-12-20"


async def test_mark_done_errors(hass, hass_storage, freezer):
    data = await setup(hass, hass_storage, freezer)
    with pytest.raises(ServiceValidationError):
        await call(hass, "mark_done", {"pet": "Loki", "care_item": "Nexgard"})
    with pytest.raises(ServiceValidationError):
        await call(hass, "mark_done", {"entity_id": ["sensor.thor_nexgard_due", "sensor.thor_age"]})
    with pytest.raises(ServiceValidationError):
        await call(hass, "mark_done", {"pet": "Thor"})
    assert data.pets[0]["care"][0]["last_done"] == "2026-11-01"  # nothing written


async def test_feed_presses_button(hass, hass_storage, freezer):
    data = await setup(hass, hass_storage, freezer, [thor(feeder_entity="button.feeder")])
    presses = async_mock_service(hass, "button", "press")
    await call(hass, "feed", {"pet": "Thor"})
    assert presses[0].data["entity_id"] == "button.feeder"
    assert data.pets[0]["last_fed"].startswith("2026-11-20T20:00:00")
    assert hass.states.get("sensor.thor_last_fed").state == "2026-11-20T20:00:00+00:00"


async def test_log_weight_pounds(hass, hass_storage, freezer):
    data = await setup(hass, hass_storage, freezer)
    await call(hass, "log_weight", {"pet": "Thor", "weight": 11, "unit": "lb"})
    assert data.pets[0]["weights"][-1] == {"date": "2026-11-20", "value": pytest.approx(4.99, abs=0.01)}
    assert float(hass.states.get("sensor.thor_weight").state) == pytest.approx(4.99, abs=0.01)


async def test_mark_done_logs_dose_history(hass, hass_storage, freezer):
    care = [{**thor()["care"][0], "dose": "1 chew"}]
    data = await setup(hass, hass_storage, freezer, [thor(care=care)])
    await call(hass, "mark_done", {"pet": "Thor", "care_item": "Nexgard"})
    await call(hass, "mark_done", {"pet": "Thor", "care_item": "Nexgard", "date": "2026-11-21", "dose": "half chew"})
    assert data.pets[0]["care"][0]["history"] == [
        {"date": "2026-11-20", "dose": "1 chew", "by": ""},
        {"date": "2026-11-21", "dose": "half chew", "by": ""},
    ]
