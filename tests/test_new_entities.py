"""Meal, location and calendar entities."""

from homeassistant.helpers import entity_registry as er

from .common import THOR, setup, thor

MEALS = [{"id": "mmmmmmmmmmmm", "time": "07:00"}, {"id": "nnnnnnnnnnnn", "time": "18:00"}]


async def test_meal_entities(hass, hass_storage, freezer):
    data = await setup(hass, hass_storage, freezer, [thor(meals=MEALS)])  # 12:00 Pacific
    assert hass.states.get("sensor.thor_next_meal").state == "2026-11-21T02:00:00+00:00"  # 18:00 PST
    assert hass.states.get("binary_sensor.thor_meal_missed").state == "on"  # 07:00 not fed

    data.pets[0]["last_fed"] = "2026-11-20T15:30:00+00:00"  # 07:30 PST
    await data.async_save()
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.thor_meal_missed").state == "off"


async def test_no_meal_or_location_entities_without_config(hass, hass_storage, freezer):
    await setup(hass, hass_storage, freezer)
    assert hass.states.get("sensor.thor_next_meal") is None
    assert hass.states.get("binary_sensor.thor_meal_missed") is None
    assert hass.states.get("sensor.thor_location") is None


async def test_location_mirrors_linked_entity(hass, hass_storage, freezer):
    hass.states.async_set("device_tracker.thor_collar", "home")
    hass.states.async_set("sensor.thor_room", "Kitchen")
    data = await setup(hass, hass_storage, freezer, [thor(location_entity="device_tracker.thor_collar")])
    assert hass.states.get("sensor.thor_location").state == "Home"

    hass.states.async_set("device_tracker.thor_collar", "not_home")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.thor_location").state == "Away"

    data.upsert_pet(thor(location_entity="sensor.thor_room"))
    await data.async_save()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.thor_location").state == "Kitchen"
    hass.states.async_set("sensor.thor_room", "Yard")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.thor_location").state == "Yard"

    data.upsert_pet(thor())
    await data.async_save()
    await hass.async_block_till_done()
    assert er.async_get(hass).async_get("sensor.thor_location") is None


async def test_calendar_events(hass, hass_storage, freezer):
    data = await setup(hass, hass_storage, freezer)
    vet = data.upsert_vet({"name": "Valley Vet", "phone": "555-0100", "address": "1 Main St"})
    data.upsert_pet(
        thor(vet_id=vet["id"], appointments=[{"when": "2026-11-25T09:30", "reason": "Checkup"}])
    )
    await data.async_save()
    await hass.async_block_till_done()

    state = hass.states.get("calendar.petkeeper")
    assert state.attributes["message"] == "Thor: Checkup"
    assert state.attributes["location"] == "1 Main St"

    resp = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": "calendar.petkeeper", "start_date_time": "2026-11-20 00:00:00", "end_date_time": "2026-12-31 00:00:00"},
        blocking=True,
        return_response=True,
    )
    events = resp["calendar.petkeeper"]["events"]
    assert [e["summary"] for e in events] == ["Thor: Checkup", "Thor: Nexgard due"]
    assert events[0]["start"] == "2026-11-25T09:30:00-08:00"
    assert events[1]["start"] == "2026-12-01"
    assert "Valley Vet" in events[0]["description"]


async def test_due_sensor_dose_attribute(hass, hass_storage, freezer):
    await setup(hass, hass_storage, freezer, [thor(care=[{**THOR["care"][0], "dose": "1 chew"}])])
    assert hass.states.get("sensor.thor_nexgard_due").attributes["dose"] == "1 chew"
