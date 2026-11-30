"""Care reminders blueprint: schema and templates against real PetKeeper entities."""

from pathlib import Path

from homeassistant.components.blueprint.models import Blueprint
from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
from homeassistant.helpers.template import Template
from homeassistant.util.yaml import load_yaml

from .common import THOR, setup, thor

BLUEPRINT = Path(__file__).parent.parent / "blueprints/automation/petkeeper/care_reminders.yaml"


def load():
    data = load_yaml(BLUEPRINT)
    Blueprint(data, expected_domain="automation", schema=BLUEPRINT_SCHEMA)  # raises if invalid
    return data


def render(hass, template, **variables):
    return Template(template, hass).async_render(variables)


async def test_items_and_messages(hass, hass_storage, freezer):
    rabies = {"id": "rrrrrrrrrrrr", "name": "Rabies", "interval": {"n": 1, "unit": "years"}}
    soon = {"id": "bbbbbbbbbbbb", "name": "Bath", "last_done": "2026-10-23", "interval": {"n": 1, "unit": "months"}}
    late = {"id": "nnnnnnnnnnnn", "name": "Nails", "last_done": "2026-10-01", "interval": {"n": 6, "unit": "weeks"}}
    await setup(hass, hass_storage, freezer, [thor(care=[*THOR["care"], rabies, soon, late])])
    data = load()
    items = data["variables"]["items"]

    overdue = render(hass, items, statuses=["overdue"])
    assert sorted(overdue) == ["sensor.thor_nails_due", "sensor.thor_rabies_due"]
    with_soon = render(hass, items, statuses=["overdue", "due_soon"])
    assert sorted(with_soon) == ["sensor.thor_bath_due", "sensor.thor_nails_due", "sensor.thor_rabies_due"]

    step = data["actions"][0]["choose"][0]["sequence"][0]["repeat"]["sequence"][0]
    msg = lambda e: render(hass, step["message"], repeat={"item": e}).strip()  # noqa: E731
    assert msg("sensor.thor_rabies_due") == "Rabies has never been done."
    assert msg("sensor.thor_nails_due") == "Nails is 8 days overdue."
    assert msg("sensor.thor_bath_due") == "Bath is due in 3 days."
    assert render(hass, step["title"], repeat={"item": "sensor.thor_bath_due"}) == "Thor"
    assert step["data"]["actions"][0]["action"] == "PETKEEPER_DONE|{{ repeat.item }}"


async def test_done_action_condition(hass, hass_storage, freezer):
    await setup(hass, hass_storage, freezer)
    cond = load()["actions"][0]["choose"][1]["conditions"][1]["value_template"]
    ok = lambda action: render(hass, cond, trigger={"event": {"data": {"action": action}}})  # noqa: E731
    assert ok("PETKEEPER_DONE|sensor.thor_nexgard_due") is True
    assert ok("PETKEEPER_DONE|light.kitchen") is False
    assert ok("OTHER|sensor.thor_nexgard_due") is False
    assert ok("PETKEEPER_DONE") is False


async def test_mark_done_accepts_due_sensor_from_notification(hass, hass_storage, freezer):
    await setup(hass, hass_storage, freezer)
    await hass.services.async_call(
        "petkeeper", "mark_done", {"entity_id": "sensor.thor_nexgard_due"}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get("sensor.thor_nexgard_due").state == "2026-12-20"
