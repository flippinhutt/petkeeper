"""Per-minute meal ticker: auto-feed and missed-meal refresh."""

from datetime import timedelta

from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from .common import setup, thor


async def advance(hass, freezer, minutes):
    for _ in range(minutes):
        freezer.tick(timedelta(minutes=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()


async def test_auto_feed_once_at_meal_time(hass, hass_storage, freezer):
    # setup freezes at 12:00 Pacific
    pet = thor(meals=[{"id": "mmmmmmmmmmmm", "time": "12:02"}], auto_feed=True, feeder_entity="button.feeder")
    data = await setup(hass, hass_storage, freezer, [pet])
    presses = async_mock_service(hass, "button", "press")
    await advance(hass, freezer, 4)
    assert len(presses) == 1
    assert data.pets[0]["last_fed"] is not None


async def test_missed_meal_notifies(hass, hass_storage, freezer):
    pet = thor(meals=[{"id": "mmmmmmmmmmmm", "time": "11:01"}])
    data = await setup(hass, hass_storage, freezer, [pet])  # 12:00, meal 11:01 not yet missed
    calls = []
    data.async_add_listener(lambda: calls.append(1))
    await advance(hass, freezer, 1)
    assert calls == [1]  # 12:01: grace over -> missed flips, entities refresh
    await advance(hass, freezer, 2)
    assert calls == [1]  # no change, no refresh
