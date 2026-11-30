"""PetKeeper calendar: vet appointments and care due dates."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.calendar import (
    CalendarEntity,
    CalendarEntityFeature,
    CalendarEvent,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import PetKeeperConfigEntry
from .models import new_id, next_due
from .store import PetData

APPOINTMENT_LENGTH = timedelta(hours=1)


async def async_setup_entry(
    hass: HomeAssistant, entry: PetKeeperConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([PetCalendar(entry.runtime_data, entry.entry_id)])


class PetCalendar(CalendarEntity):
    """One calendar for all pets. Appointments can be added, edited and deleted here;
    care due dates are read-only (mark them done instead)."""

    _attr_has_entity_name = True
    _attr_supported_features = (
        CalendarEntityFeature.CREATE_EVENT
        | CalendarEntityFeature.UPDATE_EVENT
        | CalendarEntityFeature.DELETE_EVENT
    )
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

    # ---- editing (appointments only) ----
    def _pet_for(self, summary: str) -> tuple[dict, str]:
        """Pet named before ':' in the title (or the only pet), and the rest as the reason."""
        name, sep, rest = summary.partition(":")
        if sep and (pet := self._data.find_pet(name)):
            return pet, rest.strip()
        if len(self._data.pets) == 1:
            return self._data.pets[0], summary.strip()
        raise ServiceValidationError("Start the title with the pet's name, e.g. 'Zoe: Dental'")

    def _find(self, uid: str) -> tuple[dict, dict]:
        for pet in self._data.pets:
            for appt in pet.get("appointments") or []:
                if appt["id"] == uid:
                    return pet, appt
            if any(c["id"] == uid for c in pet["care"]):
                raise ServiceValidationError(
                    "Care due dates can't be edited here; mark the item done in PetKeeper"
                )
        raise ServiceValidationError("Unknown PetKeeper event")

    @staticmethod
    def _when(start: datetime | date) -> str:
        if isinstance(start, datetime):
            return dt_util.as_local(start).strftime("%Y-%m-%dT%H:%M")
        return f"{start.isoformat()}T09:00"  # all-day: assume a morning visit

    def _appointment(self, event: dict[str, Any], uid: str) -> tuple[dict, dict]:
        pet, reason = self._pet_for(event.get("summary") or "")
        return pet, {
            "id": uid,
            "when": self._when(event["dtstart"]),
            "reason": reason[:100],
            "notes": (event.get("description") or "")[:500],
        }

    async def _save(self) -> None:
        for pet in self._data.pets:
            pet.setdefault("appointments", []).sort(key=lambda a: a["when"])
        await self._data.async_save()

    async def async_create_event(self, **kwargs: Any) -> None:
        pet, appt = self._appointment(kwargs, new_id())
        pet.setdefault("appointments", []).append(appt)
        await self._save()

    async def async_update_event(
        self,
        uid: str,
        event: dict[str, Any],
        recurrence_id: str | None = None,
        recurrence_range: str | None = None,
    ) -> None:
        old_pet, old = self._find(uid)
        pet, appt = self._appointment(event, uid)
        old_pet["appointments"].remove(old)
        pet.setdefault("appointments", []).append(appt)
        await self._save()

    async def async_delete_event(
        self,
        uid: str,
        recurrence_id: str | None = None,
        recurrence_range: str | None = None,
    ) -> None:
        pet, appt = self._find(uid)
        pet["appointments"].remove(appt)
        await self._save()
