"""PetKeeper calendar: vet appointments and care due dates."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import PetKeeperConfigEntry
from .models import next_due
from .store import PetData

APPOINTMENT_LENGTH = timedelta(hours=1)


async def async_setup_entry(
    hass: HomeAssistant, entry: PetKeeperConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([PetCalendar(entry.runtime_data, entry.entry_id)])


class PetCalendar(CalendarEntity):
    """One calendar for all pets (read-only; appointments are edited in the card)."""

    _attr_has_entity_name = True
    _attr_translation_key = "pets"
    _attr_should_poll = False
    _attr_icon = "mdi:paw"

    def __init__(self, data: PetData, entry_id: str) -> None:
        self._data = data
        self._attr_unique_id = f"{entry_id}_calendar"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._data.async_add_listener(self.async_write_ha_state))

    def _events(self) -> list[CalendarEvent]:
        tz = dt_util.get_default_time_zone()
        events = []
        for pet in self._data.pets:
            vet = self._data.vet(pet.get("vet_id") or "") or {}
            for appt in pet.get("appointments") or []:
                start = datetime.fromisoformat(appt["when"]).replace(tzinfo=tz)
                details = [vet.get("name"), vet.get("phone"), appt.get("notes")]
                events.append(
                    CalendarEvent(
                        start=start,
                        end=start + APPOINTMENT_LENGTH,
                        summary=f"{pet['name']}: {appt.get('reason') or 'Vet appointment'}",
                        location=vet.get("address") or None,
                        description="\n".join(d for d in details if d) or None,
                        uid=appt["id"],
                    )
                )
            for care in pet["care"]:
                if due := next_due(care):
                    events.append(
                        CalendarEvent(
                            start=due,
                            end=due + timedelta(days=1),
                            summary=f"{pet['name']}: {care['name']} due",
                            uid=care["id"],
                        )
                    )
        return sorted(events, key=lambda e: e.start_datetime_local)

    @property
    def event(self) -> CalendarEvent | None:
        now = dt_util.now()
        return next((e for e in self._events() if e.end_datetime_local > now), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return [
            e
            for e in self._events()
            if e.start_datetime_local < end_date and e.end_datetime_local > start_date
        ]
