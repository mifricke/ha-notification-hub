"""Tests for camera snapshots, clips, protected media and cleanup."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from http import HTTPStatus
import os
from pathlib import Path
import time
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
import jwt
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from homeassistant.components.camera import Image
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from custom_components.notification_hub.const import CONF_EXTERNAL_URL, DOMAIN
from custom_components.notification_hub.media import (
    async_cleanup_media,
    async_preload_stream_enabled,
    media_dir,
)

CAMERA = "camera.front_door"
JPEG = b"\xff\xd8fake-jpeg\xff\xd9"
MP4 = b"fake-mp4-data"


@pytest.fixture
def options(options):
    """Use a fixed external URL."""
    return {**options, CONF_EXTERNAL_URL: "https://ha.example.org"}


@pytest.fixture
def snapshot():
    """Return a fake camera image."""
    with patch(
        "custom_components.notification_hub.media.camera_component.async_get_image",
        return_value=Image("image/jpeg", JPEG),
    ) as mock:
        yield mock


class FakeRecorder:
    """Fake ``camera.record`` that finishes when the test says so."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.calls: list[ServiceCall] = []
        self.done = asyncio.Event()
        self.content = MP4
        self.fail = False

        async def _record(call: ServiceCall) -> None:
            self.calls.append(call)
            await self.done.wait()
            if self.fail:
                raise HomeAssistantError("stream already recording")
            Path(call.data["filename"]).write_bytes(self.content)

        hass.services.async_register("camera", "record", _record)


@pytest.fixture
def recorder(hass: HomeAssistant) -> FakeRecorder:
    """Register the fake recorder."""
    return FakeRecorder(hass)


@pytest.fixture(autouse=True)
def preload_on():
    """Pretend that "preload stream" is on, unless a test changes it."""
    with patch(
        "custom_components.notification_hub.media.async_preload_stream_enabled",
        return_value=True,
    ) as mock:
        yield mock


async def _send(hass: HomeAssistant, **data):
    data = {"title": "Front door", "message": "Doorbell", "camera": CAMERA, **data}
    response = await hass.services.async_call(
        DOMAIN, "send", data, blocking=True, return_response=True
    )
    await hass.async_block_till_done()
    return response


def _claims(url: str) -> dict:
    token = url.split("authSig=")[1]
    return jwt.decode(token, options={"verify_signature": False})


async def test_snapshot_in_history_and_push(
    hass: HomeAssistant, phones, setup_entry, snapshot
) -> None:
    """The snapshot is stored, recorded in the history and attached to the push."""
    await _send(hass)
    [entry] = setup_entry.runtime_data.history.entries
    assert entry["camera"] == CAMERA
    assert entry["video"] == ""
    name = entry["image"].removeprefix("/api/notification_hub/media/")
    assert len(name) == len("20261213_081400_0123456789.jpg")
    assert (media_dir(hass) / name).read_bytes() == JPEG

    image_url = phones.calls[0].data["data"]["image"]
    assert image_url.startswith(f"https://ha.example.org{entry['image']}?authSig=")
    claims = _claims(image_url)
    assert claims["exp"] - claims["iat"] == 24 * 3600


async def test_critical_id_matches_files_and_signature_covers_window(
    hass: HomeAssistant, phones, setup_entry, snapshot
) -> None:
    """The id of a critical message is derived from the file name."""
    response = await _send(hass, priority="critical", repeat_interval=5, max_repeats=10)
    entry = setup_entry.runtime_data.history.entries[0]
    assert response["id"] == "notification_" + entry["image"].rsplit("/", 1)[
        1
    ].removesuffix(".jpg")
    claims = _claims(phones.calls[0].data["data"]["image"])
    assert claims["exp"] - claims["iat"] >= 24 * 3600 + 50 * 60 - 5


async def test_snapshot_failure(
    hass: HomeAssistant, phones, setup_entry, snapshot
) -> None:
    """Without a snapshot the message is still sent and recorded."""
    snapshot.side_effect = HomeAssistantError("camera offline")
    await _send(hass)
    assert phones.calls[0].data["data"].get("image") is None
    assert setup_entry.runtime_data.history.entries[0]["image"] == ""


async def test_relative_image_without_external_url(
    hass: HomeAssistant, phones, setup_entry, snapshot
) -> None:
    """Without an external URL the push carries the relative, unsigned path."""
    with patch(
        "custom_components.notification_hub.hub.external_base_url", return_value=None
    ):
        await _send(hass)
    entry = setup_entry.runtime_data.history.entries[0]
    assert phones.calls[0].data["data"]["image"] == entry["image"]
    assert "authSig" not in entry["image"]


async def test_video_filled_in_later(
    hass: HomeAssistant, phones, setup_entry, snapshot, recorder
) -> None:
    """The push and the entry come first, the clip is added when complete."""
    response = await hass.services.async_call(
        DOMAIN,
        "send",
        {"title": "t", "message": "m", "camera": CAMERA, "video": True},
        blocking=True,
        return_response=True,
    )
    for _ in range(3):
        await asyncio.sleep(0)
    # Push already sent with image while the recording is still running
    assert len(phones.calls) == 1 and phones.calls[0].data["data"]["image"]
    entry = setup_entry.runtime_data.history.entries[0]
    assert entry["video"] == ""
    assert recorder.calls[0].data["entity_id"] == CAMERA
    assert recorder.calls[0].data["duration"] == 10
    assert recorder.calls[0].data["lookback"] == 5
    assert recorder.calls[0].data["filename"] == str(
        media_dir(hass) / entry["image"].rsplit("/", 1)[1].replace(".jpg", ".mp4")
    )
    # The recording is allowed to write into the media folder
    assert str(media_dir(hass).resolve()) in hass.config.allowlist_external_dirs

    recorder.done.set()
    await hass.async_block_till_done()
    updated = setup_entry.runtime_data.history.entries[0]
    assert updated["video"] == entry["image"].replace(".jpg", ".mp4")
    assert {k: v for k, v in updated.items() if k != "video"} == {
        k: v for k, v in entry.items() if k != "video"
    }
    assert updated["time"] == response["time"]


@pytest.mark.parametrize("problem", ["fail", "empty"])
async def test_video_failure_keeps_image(
    hass: HomeAssistant, phones, setup_entry, snapshot, recorder, problem: str
) -> None:
    """A failed or empty recording leaves the entry with its image."""
    recorder.fail = problem == "fail"
    recorder.content = b""
    recorder.done.set()
    await _send(hass, video=True)
    entry = setup_entry.runtime_data.history.entries[0]
    assert entry["image"] and entry["video"] == ""


async def test_video_without_camera_is_ignored(
    hass: HomeAssistant, phones, setup_entry, recorder
) -> None:
    """``video`` alone does nothing."""
    await _send(hass, camera=None, video=True)
    assert recorder.calls == []


async def test_preload_stream_repair_issue(
    hass: HomeAssistant, phones, setup_entry, snapshot, recorder, preload_on
) -> None:
    """A hint is shown when "preload stream" is off; the setting is not changed."""
    recorder.done.set()
    preload_on.return_value = False
    await _send(hass, video=True)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"preload_stream_{CAMERA}")
    assert issue is not None and issue.translation_key == "preload_stream"

    preload_on.return_value = True
    await _send(hass, video=True)
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, f"preload_stream_{CAMERA}") is None
    )


# --- protected media ------------------------------------------------------------


async def test_media_view_requires_auth(
    hass: HomeAssistant, setup_entry, hass_client, hass_client_no_auth
) -> None:
    """Media is only served with a session or a valid signature."""
    from homeassistant.components.http.auth import async_sign_path

    name = "20261213_081400_0123456789.jpg"
    (media_dir(hass) / name).write_bytes(JPEG)
    path = f"/api/notification_hub/media/{name}"

    anonymous = await hass_client_no_auth()
    assert (await anonymous.get(path)).status == HTTPStatus.UNAUTHORIZED

    signed = async_sign_path(hass, path, timedelta(minutes=5), use_content_user=True)
    response = await anonymous.get(signed)
    assert response.status == HTTPStatus.OK
    assert await response.read() == JPEG

    client = await hass_client()
    assert (await client.get(path)).status == HTTPStatus.OK
    assert (
        await client.get("/api/notification_hub/media/missing.jpg")
    ).status == HTTPStatus.NOT_FOUND
    assert (
        await client.get("/api/notification_hub/media/20261213_081400_0123456788.jpg")
    ).status == HTTPStatus.NOT_FOUND
    # Path traversal is refused (by Home Assistant's filter or by the view)
    traversal = await client.get("/api/notification_hub/media/..%2F..%2Fsecrets.yaml")
    assert traversal.status in (HTTPStatus.BAD_REQUEST, HTTPStatus.NOT_FOUND)
    assert (
        await client.get("/api/notification_hub/media/secrets.yaml")
    ).status == HTTPStatus.NOT_FOUND


async def test_websocket_signs_media(
    hass: HomeAssistant, setup_entry, hass_ws_client
) -> None:
    """The card gets signed paths for own media, other paths unchanged."""
    from custom_components.notification_hub.store import new_entry

    history = setup_entry.runtime_data.history
    history.async_add(
        new_entry(
            time=history.unique_time(),
            title="old",
            message="m",
            image="/local/snapshots/x.jpg",
            video="/local/clips/x.mp4",
        )
    )
    history.async_add(
        new_entry(
            time=history.unique_time(),
            title="new",
            message="m",
            image="/api/notification_hub/media/20261213_081400_0123456789.jpg",
        )
    )
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    assert (await client.receive_json())["success"]
    first = (await client.receive_json())["event"]["entries"]
    assert first[0]["image"].startswith(
        "/api/notification_hub/media/20261213_081400_0123456789.jpg?authSig="
    )
    assert first[1]["image"] == "/local/snapshots/x.jpg"
    assert first[1]["video"] == "/local/clips/x.mp4"

    # Signatures stay the same across updates, so the card does not rebuild
    history.async_add(new_entry(time=history.unique_time(), title="x", message="m"))
    second = (await client.receive_json())["event"]["entries"]
    assert second[1]["image"] == first[0]["image"]

    # Stored entries stay unsigned
    assert "authSig" not in history.entries[1]["image"]


# --- cleanup -------------------------------------------------------------------------


async def test_cleanup_removes_old_files(hass: HomeAssistant, setup_entry) -> None:
    """Only own media files older than the limit are deleted."""
    folder = media_dir(hass)
    old = folder / "20250101_000000_0000000001.jpg"
    old_clip = folder / "20250101_000000_0000000001.mp4"
    new = folder / "20261213_000000_0000000002.jpg"
    foreign = folder / "notes.txt"
    for path in (old, old_clip, new, foreign):
        path.write_bytes(b"x")
    past = time.time() - 31 * 86400
    for path in (old, old_clip, foreign):
        os.utime(path, (past, past))

    assert await async_cleanup_media(hass, 30) == 2
    assert not old.exists() and not old_clip.exists()
    assert new.exists() and foreign.exists()


async def test_daily_cleanup_runs_at_night(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, setup_entry
) -> None:
    """The cleanup runs daily at 03:17 with the configured age."""
    with patch(
        "custom_components.notification_hub.async_cleanup_media", return_value=0
    ) as cleanup:
        now = dt_util.now()
        target = now.replace(hour=3, minute=17, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        freezer.move_to(target)
        async_fire_time_changed(hass, target)
        await hass.async_block_till_done()
    cleanup.assert_called_once_with(hass, 30)


async def test_preload_stream_lookup_with_camera_component(hass: HomeAssistant) -> None:
    """The lookup reads the camera preferences without changing them."""
    from homeassistant.components.camera import DATA_CAMERA_PREFS
    from homeassistant.setup import async_setup_component

    # Unpatched function (imported before the autouse patch is applied)
    assert await async_preload_stream_enabled(hass, CAMERA) is None
    assert await async_setup_component(hass, "camera", {})
    assert await async_preload_stream_enabled(hass, CAMERA) is False
    await hass.data[DATA_CAMERA_PREFS].async_update(CAMERA, preload_stream=True)
    assert await async_preload_stream_enabled(hass, CAMERA) is True
