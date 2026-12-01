"""Base entities and live add/remove of entities as pets change."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .store import PetData


class PetEntity(Entity):
    """Entity belonging to one pet (one device per pet)."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, data: PetData, pet: dict, key: str) -> None:
        self._data = data
        self._pet_id = pet["id"]
        self._attr_unique_id = f"{pet['id']}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, pet["id"])},
            name=pet["name"],
            manufacturer="PetKeeper",
            model=pet["species"],
        )

    @property
    def pet(self) -> dict:
        return self._data.pet(self._pet_id) or {}

    @property
    def available(self) -> bool:
        return bool(self.pet)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._data.async_add_listener(self._handle_change))

    @callback
    def _handle_change(self) -> None:
        if self.available:
            self.async_write_ha_state()


class CareEntity(PetEntity):
    """Entity for one care item of a pet."""

    def __init__(self, data: PetData, pet: dict, care: dict, suffix: str) -> None:
        super().__init__(data, pet, f"{care['id']}_{suffix}")
        self._care_id = care["id"]
        self._attr_translation_key = f"care_{suffix}"

    @property
    def care(self) -> dict:
        return next((c for c in self.pet.get("care", []) if c["id"] == self._care_id), {})

    @property
    def available(self) -> bool:
        return bool(self.care)

    @property
    def translation_placeholders(self) -> dict[str, str]:
        return {"care": self.care.get("name", "")}

    @property
    def name(self):
        # Entity.name is cached; recompute so a renamed care item shows its new name.
        # shortcut: the entity_id word ("due"/"overdue") follows the UI language, fine unless ids must be English
        if not self.platform_data:
            return self._name_internal(None, {})
        return self._name_internal(self._device_class_name, self.platform_data.platform_translations)


class FoodEntity(Entity):
    """Entity for a shared food (not tied to one pet's device)."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, data: PetData, food: dict, key: str) -> None:
        self._data = data
        self._food_id = food["id"]
        self._attr_unique_id = f"food-{food['id']}-{key}"  # hyphens: pet unique ids split on "_"
        self._attr_translation_key = key

    @property
    def food(self) -> dict:
        return self._data.food(self._food_id) or {}

    @property
    def available(self) -> bool:
        return bool(self.food)

    @property
    def translation_placeholders(self) -> dict[str, str]:
        return {"food": self.food.get("name", "")}

    @property
    def name(self):
        # recomputed (Entity.name is cached) so renaming the food renames the entity
        if not self.platform_data:
            return self._name_internal(None, {})
        return self._name_internal(self._device_class_name, self.platform_data.platform_translations)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._data.async_add_listener(self._handle_change))

    @callback
    def _handle_change(self) -> None:
        if self.available:
            self.async_write_ha_state()


@callback
def async_sync_entities(
    hass: HomeAssistant,
    entry: ConfigEntry,
    data: PetData,
    async_add_entities: AddEntitiesCallback,
    build: Callable[[PetData, dict], Iterable[Entity]],
    platform: str,
    shared: Callable[[PetData], Iterable[Entity]] | None = None,
) -> None:
    """Add entities for new pets/care items and remove gone ones, on every change."""
    current: set[str] = set()

    @callback
    def sync() -> None:
        wanted = {e.unique_id: e for pet in data.pets for e in build(data, pet)}
        if shared:
            wanted.update((e.unique_id, e) for e in shared(data))
        registry = er.async_get(hass)
        for unique_id in current - wanted.keys():
            current.discard(unique_id)
            if entity_id := registry.async_get_entity_id(platform, DOMAIN, unique_id):
                registry.async_remove(entity_id)
        if new := [e for uid, e in wanted.items() if uid not in current]:
            current.update(e.unique_id for e in new)
            async_add_entities(new)

    sync()
    entry.async_on_unload(data.async_add_listener(sync))
