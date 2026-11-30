"""Pet photo image entity."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import PetKeeperConfigEntry
from .entity import PetEntity, async_sync_entities
from .store import PetData

CONTENT_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


async def async_setup_entry(
    hass: HomeAssistant, entry: PetKeeperConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    def build(data: PetData, pet: dict):
        yield PhotoImage(hass, data, pet)

    async_sync_entities(hass, entry, entry.runtime_data, async_add_entities, build, "image")


class PhotoImage(PetEntity, ImageEntity):
    _attr_translation_key = "photo"

    def __init__(self, hass: HomeAssistant, data: PetData, pet: dict) -> None:
        PetEntity.__init__(self, data, pet, "photo")
        ImageEntity.__init__(self, hass)

    @property
    def image_last_updated(self) -> datetime | None:
        updated = self.pet.get("photo_updated")
        return dt_util.parse_datetime(updated) if isinstance(updated, str) else None

    @property
    def content_type(self) -> str:
        photo = self.pet.get("photo") or ""
        return CONTENT_TYPES.get(photo.rpartition(".")[2], "image/jpeg")

    async def async_image(self) -> bytes | None:
        path = self._data.photo_path(self.pet)
        if path is None:
            return None
        return await self.hass.async_add_executor_job(_read, path)


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None
