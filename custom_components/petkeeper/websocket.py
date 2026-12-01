"""Websocket API used by the PetKeeper card."""

from __future__ import annotations

import base64
import binascii
from typing import Any

import voluptuous as vol
from voluptuous.humanize import humanize_error

from homeassistant.components import websocket_api
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .models import BUILTIN_SPECIES, default_care, enrich_pet, food_days_left
from .store import PetData, loaded_data

MAX_PHOTO_BYTES = 2 * 1024 * 1024


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    for command in (
        ws_subscribe, ws_save, ws_delete, ws_photo_upload,
        ws_vet_save, ws_vet_delete, ws_food_save, ws_food_delete,
    ):
        websocket_api.async_register_command(hass, command)


def pet_device(hass: HomeAssistant, pet_id: str) -> dr.DeviceEntry | None:
    """Device of a pet (works before and after HA 2026.10 device lookup changes)."""
    entry = hass.config_entries.async_loaded_entries(DOMAIN)[0]
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return next((d for d in devices if (DOMAIN, pet_id) in d.identifiers), None)


def _data(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> PetData | None:
    if (data := loaded_data(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "PetKeeper is not set up")
    return data


@websocket_api.websocket_command({vol.Required("type"): "petkeeper/subscribe"})
@callback
def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Send all pets now and after every change."""
    if (data := _data(hass, connection, msg)) is None:
        return
    registry = er.async_get(hass)

    @callback
    def push(*_: Any) -> None:
        now = dt_util.now()
        pets = []
        for pet in data.pets:
            enriched = enrich_pet(pet, now.date(), data.due_soon_days, now)
            enriched["food_days_left"] = food_days_left(data.food(pet.get("food_id") or ""), data.pets)
            enriched["photo_entity"] = registry.async_get_entity_id(
                "image", DOMAIN, f"{pet['id']}_photo"
            )
            pets.append(enriched)
        connection.send_message(
            websocket_api.event_message(
                msg["id"],
                {
                    "pets": pets,
                    "species": BUILTIN_SPECIES + data.custom_species,
                    "vets": data.vets,
                    "foods": data.foods,
                    "default_care": {s: default_care(s) for s in ("Dog", "Cat", "Other")},
                },
            )
        )

    @callback
    def photo_entity_changed(event: Event) -> None:
        # photo entities are registered after the save that created them
        if event.data["entity_id"].startswith("image.") and event.data["action"] != "remove":
            push()

    unsubs = [
        data.async_add_listener(push),
        hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, photo_entity_changed),
    ]
    connection.subscriptions[msg["id"]] = lambda: [unsub() for unsub in unsubs]
    connection.send_result(msg["id"])
    push()


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "petkeeper/pet/save", vol.Required("pet"): dict}
)
@websocket_api.async_response
async def ws_save(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Add or update a pet."""
    if (data := _data(hass, connection, msg)) is None:
        return
    try:
        pet = data.upsert_pet(msg["pet"])
    except vol.Invalid as err:
        connection.send_error(
            msg["id"], websocket_api.ERR_INVALID_FORMAT, humanize_error(msg["pet"], err)
        )
        return
    await data.async_save()
    if device := pet_device(hass, pet["id"]):
        dr.async_get(hass).async_update_device(device.id, name=pet["name"], model=pet["species"])
    connection.send_result(msg["id"], {"id": pet["id"]})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "petkeeper/pet/delete", vol.Required("pet_id"): str}
)
@websocket_api.async_response
async def ws_delete(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Delete a pet, its photo and its device."""
    if (data := _data(hass, connection, msg)) is None:
        return
    if (pet := data.pet(msg["pet_id"])) is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Unknown pet")
        return
    data.pets.remove(pet)
    await hass.async_add_executor_job(data.delete_photo, pet["id"])
    await data.async_save()
    if device := pet_device(hass, pet["id"]):
        dr.async_get(hass).async_remove_device(device.id)
    connection.send_result(msg["id"])


def _image_ext(raw: bytes) -> str | None:
    if raw.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    return None


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "petkeeper/photo/upload",
        vol.Required("pet_id"): str,
        vol.Required("data"): str,
    }
)
@websocket_api.async_response
async def ws_photo_upload(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Store a pet photo (base64 JPEG/PNG/WebP, max 2 MB)."""
    if (data := _data(hass, connection, msg)) is None:
        return
    if (pet := data.pet(msg["pet_id"])) is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Unknown pet")
        return
    try:
        raw = base64.b64decode(msg["data"], validate=True)
    except binascii.Error:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, "Photo is not base64")
        return
    if len(raw) > MAX_PHOTO_BYTES:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, "Photo is over 2 MB")
        return
    if (ext := _image_ext(raw)) is None:
        connection.send_error(
            msg["id"], websocket_api.ERR_INVALID_FORMAT, "Photo must be JPEG, PNG or WebP"
        )
        return
    pet["photo"] = await hass.async_add_executor_job(data.write_photo, pet["id"], raw, ext)
    pet["photo_updated"] = dt_util.utcnow().isoformat()
    await data.async_save()
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "petkeeper/vet/save", vol.Required("vet"): dict}
)
@websocket_api.async_response
async def ws_vet_save(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Add or update a vet contact."""
    if (data := _data(hass, connection, msg)) is None:
        return
    try:
        vet = data.upsert_vet(msg["vet"])
    except vol.Invalid as err:
        connection.send_error(
            msg["id"], websocket_api.ERR_INVALID_FORMAT, humanize_error(msg["vet"], err)
        )
        return
    await data.async_save()
    connection.send_result(msg["id"], {"id": vet["id"]})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "petkeeper/vet/delete", vol.Required("vet_id"): str}
)
@websocket_api.async_response
async def ws_vet_delete(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Delete a vet contact and unlink it from pets."""
    if (data := _data(hass, connection, msg)) is None:
        return
    if not data.delete_vet(msg["vet_id"]):
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Unknown vet")
        return
    await data.async_save()
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "petkeeper/food/save", vol.Required("food"): dict}
)
@websocket_api.async_response
async def ws_food_save(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Add or update a shared food."""
    if (data := _data(hass, connection, msg)) is None:
        return
    try:
        food = data.upsert_food(msg["food"])
    except vol.Invalid as err:
        connection.send_error(
            msg["id"], websocket_api.ERR_INVALID_FORMAT, humanize_error(msg["food"], err)
        )
        return
    await data.async_save()
    connection.send_result(msg["id"], {"id": food["id"]})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "petkeeper/food/delete", vol.Required("food_id"): str}
)
@websocket_api.async_response
async def ws_food_delete(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Delete a shared food and unlink it from pets."""
    if (data := _data(hass, connection, msg)) is None:
        return
    if not data.delete_food(msg["food_id"]):
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Unknown food")
        return
    await data.async_save()
    connection.send_result(msg["id"])
