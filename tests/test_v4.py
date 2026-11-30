"""v0.4: who did it, meal window, food stock, weight goal, calendar editing."""

from datetime import date

import pytest

from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockUser

from custom_components.petkeeper.const import DOMAIN

from .common import THOR, setup, thor

MEALS = [{"id": "mmmmmmmmmmmm", "time": "07:00", "portion": 200}, {"id": "nnnnnnnnnnnn", "time": "18:00", "portion": 300}]


async def test_feed_records_user_and_takes_portion(hass, hass_storage, freezer, hass_admin_user: MockUser):
    data = await setup(hass, hass_storage, freezer, [thor(meals=MEALS, food_stock=1000, food_unit="g")])
    assert float(hass.states.get("sensor.thor_food_left").state) == 1000
    assert hass.states.get("sensor.thor_food_left").attributes["unit_of_measurement"] == "g"
    assert float(hass.states.get("sensor.thor_food_days_left").state) == 2.0

    await hass.services.async_call(
        DOMAIN, "feed", {"pet": "Thor"}, blocking=True, context=Context(user_id=hass_admin_user.id)
    )
    await hass.async_block_till_done()
    # 12:00 is nearest the 07:00 meal (5 h) vs 18:00 (6 h) -> 200 g
    assert data.pets[0]["food_stock"] == 800
    assert data.pets[0]["last_fed_by"] == hass_admin_user.name
    assert hass.states.get("sensor.thor_last_fed").attributes["by"] == hass_admin_user.name

    await hass.services.async_call(DOMAIN, "add_food", {"pet": "Thor", "amount": 2000}, blocking=True)
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.thor_food_left").state) == 2800


async def test_mark_done_records_user(hass, hass_storage, freezer, hass_admin_user: MockUser):
    data = await setup(hass, hass_storage, freezer)
    await hass.services.async_call(
        DOMAIN, "mark_done", {"pet": "Thor", "care_item": "Nexgard"}, blocking=True,
        context=Context(user_id=hass_admin_user.id),
    )
    assert data.pets[0]["care"][0]["history"][-1]["by"] == hass_admin_user.name


async def test_weight_goal(hass, hass_storage, freezer):
    weights = [{"date": "2026-10-01", "value": 5.0}, {"date": "2026-11-01", "value": 5.2}]
    await setup(hass, hass_storage, freezer, [thor(weights=weights, weight_min=4.0, weight_max=5.0)])
    assert hass.states.get("binary_sensor.thor_weight_out_of_range").state == "on"
    attrs = hass.states.get("sensor.thor_weight").attributes
    assert attrs["goal_status"] == "high"
    assert attrs["trend_30d_kg"] == pytest.approx(0.2)


async def test_meal_grace_setting(hass, hass_storage, freezer):
    meals = [{"id": "mmmmmmmmmmmm", "time": "11:00"}]
    await setup(hass, hass_storage, freezer, [thor(meals=meals, meal_grace_min=90)])  # 12:00
    assert hass.states.get("binary_sensor.thor_meal_missed").state == "off"


async def test_calendar_create_update_delete(hass, hass_storage, freezer):
    luna = {**thor(), "id": "llllllllllll", "name": "Luna", "species": "Cat", "care": []}
    data = await setup(hass, hass_storage, freezer, [thor(), luna])

    async def cal(service, **kw):
        await hass.services.async_call("calendar", service, {"entity_id": "calendar.petkeeper", **kw}, blocking=True)
        await hass.async_block_till_done()

    await cal("create_event", summary="Luna: Dental", start_date_time="2026-12-02 10:00:00",
              end_date_time="2026-12-02 11:00:00", description="Fasting")
    appt = data.pets[1]["appointments"][0]
    assert (appt["when"], appt["reason"], appt["notes"]) == ("2026-12-02T10:00", "Dental", "Fasting")

    with pytest.raises(ServiceValidationError):
        await cal("create_event", summary="Dental", start_date_time="2026-12-02 10:00:00",
                  end_date_time="2026-12-02 11:00:00")

    entity = hass.data["calendar"].get_entity("calendar.petkeeper")
    await entity.async_update_event(appt["id"], {"summary": "Thor: Checkup", "dtstart": date(2026, 12, 3)})
    assert data.pets[1]["appointments"] == []
    assert data.pets[0]["appointments"][0] == {"id": appt["id"], "when": "2026-12-03T09:00", "reason": "Checkup", "notes": ""}

    with pytest.raises(ServiceValidationError):
        await entity.async_delete_event(THOR["care"][0]["id"])
    await entity.async_delete_event(appt["id"])
    assert data.pets[0]["appointments"] == []


async def test_food_unit_defaults_for_old_pets(hass, hass_storage, freezer):
    old = thor(food_stock=500)  # stored before v0.4: no food_unit key
    await setup(hass, hass_storage, freezer, [old])
    assert hass.states.get("sensor.thor_food_left").attributes["unit_of_measurement"] == "g"
