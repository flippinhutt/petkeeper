"""Websocket API tests."""

import base64

from homeassistant.helpers import entity_registry as er

from custom_components.petkeeper.websocket import pet_device

from .common import setup, thor

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20
GIF = b"GIF89a" + b"\0" * 20


async def ws(hass, hass_ws_client, token=None):
    return await (hass_ws_client(hass, token) if token else hass_ws_client(hass))


async def test_subscribe_and_push_after_save(hass, hass_storage, freezer, hass_ws_client):
    await setup(hass, hass_storage, freezer, freeze=False)
    client = await ws(hass, hass_ws_client)
    await client.send_json_auto_id({"type": "petkeeper/subscribe"})
    assert (await client.receive_json())["success"]
    event = (await client.receive_json())["event"]
    pet = event["pets"][0]
    assert pet["name"] == "Thor"
    assert pet["photo_entity"] == "image.thor_photo"
    assert pet["care"][0]["next_due"] == "2026-12-01"
    assert pet["age"] > 3.9
    assert "Dog" in event["species"]
    assert len(event["default_care"]["Dog"]) == 6

    await client.send_json_auto_id({"type": "petkeeper/pet/save", "pet": thor(name="Odin")})
    pushed = (await client.receive_json())["event"]
    assert pushed["pets"][0]["name"] == "Odin"
    result = await client.receive_json()
    assert result["success"] and result["result"] == {"id": "aaaaaaaaaaaa"}
    device = pet_device(hass, "aaaaaaaaaaaa")
    assert device.name == "Odin"


async def test_new_pet_gets_photo_entity(hass, hass_storage, freezer, hass_ws_client):
    await setup(hass, hass_storage, freezer, pets=[], freeze=False)
    client = await ws(hass, hass_ws_client)
    await client.send_json_auto_id({"type": "petkeeper/subscribe"})
    await client.receive_json()
    assert (await client.receive_json())["event"]["pets"] == []
    await client.send_json_auto_id(
        {"type": "petkeeper/pet/save", "pet": {"name": "Luna", "species": "Cat"}}
    )
    await hass.async_block_till_done()
    msgs = [await client.receive_json() for _ in range(3)]
    events = [m["event"] for m in msgs if "event" in m]
    assert events[-1]["pets"][0]["photo_entity"] == "image.luna_photo"


async def test_invalid_save(hass, hass_storage, freezer, hass_ws_client):
    await setup(hass, hass_storage, freezer, freeze=False)
    client = await ws(hass, hass_ws_client)
    await client.send_json_auto_id({"type": "petkeeper/pet/save", "pet": {"name": "", "species": "Dog"}})
    msg = await client.receive_json()
    assert not msg["success"]
    assert msg["error"]["code"] == "invalid_format"
    assert "name" in msg["error"]["message"]


async def test_read_only_user_cannot_write(
    hass, hass_storage, freezer, hass_ws_client, hass_read_only_access_token
):
    await setup(hass, hass_storage, freezer, freeze=False)
    client = await ws(hass, hass_ws_client, hass_read_only_access_token)
    await client.send_json_auto_id({"type": "petkeeper/pet/save", "pet": thor(name="Odin")})
    msg = await client.receive_json()
    assert msg["error"]["code"] == "unauthorized"
    await client.send_json_auto_id({"type": "petkeeper/subscribe"})
    assert (await client.receive_json())["success"]


async def test_photo_upload_and_delete(hass, hass_storage, freezer, hass_ws_client, tmp_path):
    data = await setup(hass, hass_storage, freezer, freeze=False)
    data.photo_dir = tmp_path
    client = await ws(hass, hass_ws_client)

    await client.send_json_auto_id(
        {"type": "petkeeper/photo/upload", "pet_id": "aaaaaaaaaaaa", "data": base64.b64encode(GIF).decode()}
    )
    assert (await client.receive_json())["error"]["code"] == "invalid_format"

    await client.send_json_auto_id(
        {"type": "petkeeper/photo/upload", "pet_id": "aaaaaaaaaaaa", "data": base64.b64encode(PNG).decode()}
    )
    assert (await client.receive_json())["success"]
    assert (tmp_path / "aaaaaaaaaaaa.png").read_bytes() == PNG
    assert data.pets[0]["photo"] == "aaaaaaaaaaaa.png"
    await hass.async_block_till_done()
    assert hass.states.get("image.thor_photo").state == data.pets[0]["photo_updated"]

    await client.send_json_auto_id({"type": "petkeeper/pet/delete", "pet_id": "aaaaaaaaaaaa"})
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    assert list(tmp_path.iterdir()) == []
    assert data.pets == []
    assert pet_device(hass, "aaaaaaaaaaaa") is None
    assert er.async_get(hass).async_get("sensor.thor_age") is None
    assert hass.states.get("sensor.thor_age") is None


async def test_vets(hass, hass_storage, freezer, hass_ws_client, hass_read_only_access_token):
    data = await setup(hass, hass_storage, freezer, freeze=False)
    client = await ws(hass, hass_ws_client)
    await client.send_json_auto_id({"type": "petkeeper/vet/save", "vet": {"name": "Valley Vet", "phone": "555"}})
    vet_id = (await client.receive_json())["result"]["id"]
    await client.send_json_auto_id({"type": "petkeeper/pet/save", "pet": thor(vet_id=vet_id)})
    assert (await client.receive_json())["success"]

    await client.send_json_auto_id({"type": "petkeeper/subscribe"})
    await client.receive_json()
    event = (await client.receive_json())["event"]
    assert event["vets"][0]["name"] == "Valley Vet"
    assert event["pets"][0]["vet_id"] == vet_id
    assert "meal_missed" in event["pets"][0]

    await client.send_json_auto_id({"type": "petkeeper/vet/save", "vet": {"name": ""}})
    assert (await client.receive_json())["error"]["code"] == "invalid_format"

    await client.send_json_auto_id({"type": "petkeeper/vet/delete", "vet_id": vet_id})
    pushed = (await client.receive_json())["event"]
    assert pushed["vets"] == [] and pushed["pets"][0]["vet_id"] is None
    assert (await client.receive_json())["success"]
    assert data.vets == []

    ro = await ws(hass, hass_ws_client, hass_read_only_access_token)
    await ro.send_json_auto_id({"type": "petkeeper/vet/save", "vet": {"name": "X"}})
    assert (await ro.receive_json())["error"]["code"] == "unauthorized"
