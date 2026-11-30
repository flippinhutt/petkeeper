"""Persistent pet data plus change listeners."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import voluptuous as vol

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .const import DOMAIN, STORAGE_KEY, STORAGE_VERSION
from .models import BUILTIN_SPECIES, VET_SCHEMA, clean_pet, new_id

SERVER_FIELDS = ("photo", "photo_updated", "last_fed", "last_fed_by")


class PetData:
    """All pets, kept as plain dicts in an HA Store."""

    def __init__(self, hass: HomeAssistant, due_soon_days: int) -> None:
        self.hass = hass
        self.due_soon_days = due_soon_days
        self.pets: list[dict] = []
        self.custom_species: list[str] = []
        self.vets: list[dict] = []
        self.photo_dir = Path(hass.config.path(DOMAIN, "photos"))
        self._store: Store[dict] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._listeners: list[Callable[[], None]] = []

    async def async_load(self) -> None:
        stored = await self._store.async_load() or {}
        self.pets = stored.get("pets", [])
        self.custom_species = stored.get("custom_species", [])
        self.vets = stored.get("vets", [])

    async def async_save(self) -> None:
        await self._store.async_save(
            {"pets": self.pets, "custom_species": self.custom_species, "vets": self.vets}
        )
        self.notify()

    @callback
    def notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def pet(self, pet_id: str) -> dict | None:
        return next((p for p in self.pets if p["id"] == pet_id), None)

    def find_pet(self, ref: str) -> dict | None:
        """Pet by id or case-insensitive name."""
        ref = ref.strip()
        return self.pet(ref) or next(
            (p for p in self.pets if p["name"].casefold() == ref.casefold()), None
        )

    @staticmethod
    def find_care(pet: dict, ref: str) -> dict | None:
        """Care item by id or case-insensitive name."""
        ref = ref.strip()
        return next(
            (c for c in pet["care"] if c["id"] == ref or c["name"].casefold() == ref.casefold()),
            None,
        )

    def upsert_pet(self, raw: dict) -> dict:
        """Validate and add or replace a pet (in memory; call async_save after)."""
        pet = clean_pet(raw)
        old = None
        if pet.get("id"):
            if (old := self.pet(pet["id"])) is None:
                raise vol.Invalid("unknown pet id")
        else:
            pet["id"] = new_id()

        for key in ("care", "meals", "appointments"):
            old_ids = {x["id"] for x in old.get(key, [])} if old else set()
            for item in pet[key]:
                if item.get("id") not in old_ids:
                    item["id"] = new_id()
        if pet["vet_id"] and self.vet(pet["vet_id"]) is None:
            raise vol.Invalid("unknown vet id")
        pet["vet_id"] = pet["vet_id"] or None
        pet["meals"].sort(key=lambda m: m["time"])
        pet["appointments"].sort(key=lambda a: a["when"])
        pet["weights"].sort(key=lambda w: w["date"])
        for field in SERVER_FIELDS:
            pet[field] = old.get(field) if old else None

        if old:
            self.pets[self.pets.index(old)] = pet
        else:
            self.pets.append(pet)
        species = pet["species"]
        if species not in BUILTIN_SPECIES and species not in self.custom_species:
            self.custom_species.append(species)
        return pet

    def vet(self, vet_id: str) -> dict | None:
        return next((v for v in self.vets if v["id"] == vet_id), None)

    def upsert_vet(self, raw: dict) -> dict:
        """Validate and add or replace a vet (in memory; call async_save after)."""
        vet = VET_SCHEMA(raw)
        if vet.get("id"):
            if (old := self.vet(vet["id"])) is None:
                raise vol.Invalid("unknown vet id")
            self.vets[self.vets.index(old)] = vet
        else:
            vet["id"] = new_id()
            self.vets.append(vet)
        return vet

    def delete_vet(self, vet_id: str) -> bool:
        """Remove a vet and unlink it from pets (in memory)."""
        if (vet := self.vet(vet_id)) is None:
            return False
        self.vets.remove(vet)
        for pet in self.pets:
            if pet.get("vet_id") == vet_id:
                pet["vet_id"] = None
        return True

    def photo_path(self, pet: dict) -> Path | None:
        return self.photo_dir / pet["photo"] if pet.get("photo") else None

    def write_photo(self, pet_id: str, raw: bytes, ext: str) -> str:
        """Write the photo file (blocking; run in executor)."""
        self.photo_dir.mkdir(parents=True, exist_ok=True)
        self.delete_photo(pet_id)
        name = f"{pet_id}.{ext}"
        (self.photo_dir / name).write_bytes(raw)
        return name

    def delete_photo(self, pet_id: str) -> None:
        """Remove any photo file for pet_id (blocking)."""
        if self.photo_dir.is_dir():
            for path in self.photo_dir.glob(f"{pet_id}.*"):
                path.unlink()


def loaded_data(hass: HomeAssistant) -> PetData | None:
    """PetData of the loaded config entry, if any."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None
