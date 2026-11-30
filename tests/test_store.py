"""PetData store tests."""

import pytest
import voluptuous as vol

from custom_components.petkeeper.const import STORAGE_KEY
from custom_components.petkeeper.store import PetData

STORED = {
    "version": 1,
    "minor_version": 1,
    "key": STORAGE_KEY,
    "data": {
        "pets": [
            {
                "id": "aaaaaaaaaaaa",
                "name": "Thor",
                "species": "Dog",
                "photo": "aaaaaaaaaaaa.jpg",
                "photo_updated": 1,
                "last_fed": "2026-11-20T08:00:00+00:00",
                "care": [{"id": "cccccccccccc", "name": "Bath", "category": "grooming"}],
                "weights": [],
            }
        ],
        "custom_species": [],
    },
}


async def load(hass, hass_storage):
    hass_storage[STORAGE_KEY] = STORED
    data = PetData(hass, 7)
    await data.async_load()
    return data


async def test_load(hass, hass_storage):
    data = await load(hass, hass_storage)
    assert data.pets[0]["name"] == "Thor"
    assert data.find_pet("thor") is data.pets[0]
    assert data.find_pet("aaaaaaaaaaaa") is data.pets[0]
    assert data.find_pet("nobody") is None
    assert data.find_care(data.pets[0], "BATH")["id"] == "cccccccccccc"


async def test_add_pet_notifies_and_saves_custom_species(hass, hass_storage):
    data = await load(hass, hass_storage)
    calls = []
    unsub = data.async_add_listener(lambda: calls.append(1))
    pet = data.upsert_pet(
        {
            "name": "Spike",
            "species": "Hedgehog",
            "care": [{"name": "Nails", "id": "has_underscore"}],
            "weights": [{"date": "2026-11-02", "value": 1}, {"date": "2026-10-01", "value": 2}],
        }
    )
    await data.async_save()
    assert calls == [1]
    unsub()
    assert len(pet["id"]) == 12 and "_" not in pet["id"]
    assert "_" not in pet["care"][0]["id"]
    assert [w["date"] for w in pet["weights"]] == ["2026-10-01", "2026-11-02"]
    assert data.custom_species == ["Hedgehog"]
    assert hass_storage[STORAGE_KEY]["data"]["custom_species"] == ["Hedgehog"]
    assert len(hass_storage[STORAGE_KEY]["data"]["pets"]) == 2


async def test_update_keeps_server_fields(hass, hass_storage):
    data = await load(hass, hass_storage)
    pet = data.upsert_pet(
        {
            "id": "aaaaaaaaaaaa",
            "name": "Thor II",
            "species": "Dog",
            "photo": "evil.jpg",
            "care": [{"id": "cccccccccccc", "name": "Bath"}],
        }
    )
    assert pet["name"] == "Thor II"
    assert pet["photo"] == "aaaaaaaaaaaa.jpg"
    assert pet["photo_updated"] == 1
    assert pet["last_fed"] == "2026-11-20T08:00:00+00:00"
    assert pet["care"][0]["id"] == "cccccccccccc"
    assert len(data.pets) == 1
    assert data.custom_species == []


async def test_unknown_id_raises(hass, hass_storage):
    data = await load(hass, hass_storage)
    with pytest.raises(vol.Invalid):
        data.upsert_pet({"id": "zzzzzzzzzzzz", "name": "X", "species": "Dog"})


async def test_photo_files(hass, hass_storage, tmp_path):
    data = await load(hass, hass_storage)
    data.photo_dir = tmp_path / "photos"
    assert data.write_photo("aaaaaaaaaaaa", b"one", "png") == "aaaaaaaaaaaa.png"
    assert data.write_photo("aaaaaaaaaaaa", b"two", "jpg") == "aaaaaaaaaaaa.jpg"
    assert sorted(p.name for p in data.photo_dir.iterdir()) == ["aaaaaaaaaaaa.jpg"]
    assert data.photo_path(data.pets[0]).read_bytes() == b"two"
    data.delete_photo("aaaaaaaaaaaa")
    assert list(data.photo_dir.iterdir()) == []


async def test_vets_and_new_ids(hass, hass_storage):
    data = await load(hass, hass_storage)
    vet = data.upsert_vet({"name": "Valley Vet", "phone": "555-0100"})
    pet = data.upsert_pet(
        {
            "id": "aaaaaaaaaaaa",
            "name": "Thor",
            "species": "Dog",
            "vet_id": vet["id"],
            "meals": [{"time": "18:00"}, {"time": "07:00", "id": "bad_id"}],
            "appointments": [{"when": "2026-12-01T09:00"}],
        }
    )
    await data.async_save()
    assert [x["time"] for x in pet["meals"]] == ["07:00", "18:00"]
    assert all(len(x["id"]) == 12 and "_" not in x["id"] for x in pet["meals"] + pet["appointments"])
    assert hass_storage[STORAGE_KEY]["data"]["vets"][0]["name"] == "Valley Vet"
    with pytest.raises(vol.Invalid):
        data.upsert_pet({"id": "aaaaaaaaaaaa", "name": "Thor", "species": "Dog", "vet_id": "nope"})
    assert data.delete_vet(vet["id"]) is True
    assert data.pets[0]["vet_id"] is None and data.vets == []
