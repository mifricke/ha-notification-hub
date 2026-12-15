"""Tests for storing the data in or outside of backups."""

from __future__ import annotations

from datetime import timedelta
import os
from pathlib import Path
import shutil
import time
from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from custom_components.notification_hub.const import (
    CONF_INCLUDE_IN_BACKUP,
    DOMAIN,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from custom_components.notification_hub.location import (
    CACHE_DIR,
    DataStore,
    data_location,
    move_data,
)
from custom_components.notification_hub.media import media_dir, media_path
from custom_components.notification_hub.store import new_entry

JPEG = b"\xff\xd8fake-jpeg\xff\xd9"


def _clean(hass: HomeAssistant) -> None:
    for folder in (
        Path(hass.config.path(DOMAIN)),
        Path(hass.config.path(CACHE_DIR, DOMAIN)),
    ):
        shutil.rmtree(folder, ignore_errors=True)
    for location in (data_location(hass, True), data_location(hass, False)):
        for path in (location.history, location.critical):
            path.unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def clean_folders(hass: HomeAssistant):
    """Start and end every test without data in either place."""
    _clean(hass)
    yield
    _clean(hass)


def _name(n: int) -> str:
    return f"20261214_18420{n}_000000000{n}.jpg"


def _entry(n: int, **kwargs: Any) -> dict[str, Any]:
    moment = dt_util.now().replace(microsecond=0) - timedelta(minutes=n)
    return new_entry(
        time=moment.isoformat(timespec="milliseconds"),
        title=f"n{n}",
        message="",
        **kwargs,
    )


async def _setup(hass: HomeAssistant, options: dict[str, Any]) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    # The cleanup after start runs as a background task
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


def test_locations(hass: HomeAssistant) -> None:
    """In backups: the old places; otherwise .cache, which backups leave out."""
    inside = data_location(hass, True)
    outside = data_location(hass, False)
    assert inside.history == Path(
        hass.config.path(".storage", "notification_hub.history")
    )
    assert inside.critical == Path(
        hass.config.path(".storage", "notification_hub.critical")
    )
    assert inside.media == Path(hass.config.path("notification_hub", "media"))
    base = Path(hass.config.path(".cache", "notification_hub"))
    assert (outside.history, outside.critical, outside.media) == (
        base / "notification_hub.history",
        base / "notification_hub.critical",
        base / "media",
    )


def test_store_path_is_set_before_store_init(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Newer Home Assistant versions read ``path`` inside ``Store.__init__``."""
    original = Store.__init__
    seen: list[str] = []

    def init(self: Store, *args: Any, **kwargs: Any) -> None:
        seen.append(self.path)
        original(self, *args, **kwargs)

    monkeypatch.setattr(Store, "__init__", init)
    file = data_location(hass, False).history
    store = DataStore(hass, STORAGE_VERSION, STORAGE_KEY, file)
    assert seen == [str(file)]
    assert store.path == str(file)


def test_move_data(hass: HomeAssistant) -> None:
    """Stores and media files move; a newer target store is kept."""
    inside = data_location(hass, True)
    outside = data_location(hass, False)
    inside.media.mkdir(parents=True)
    (inside.media / _name(1)).write_bytes(JPEG)
    (inside.media / _name(2)).write_bytes(b"old")
    outside.media.mkdir(parents=True)
    (outside.media / _name(2)).write_bytes(b"new")
    inside.history.parent.mkdir(parents=True, exist_ok=True)
    inside.history.write_text("history")
    inside.critical.write_text("old critical")
    os.utime(inside.critical, (time.time() - 60, time.time() - 60))
    outside.critical.write_text("new critical")

    assert move_data(inside, outside, Path(hass.config.config_dir)) == 1
    assert outside.history.read_text() == "history"
    assert outside.critical.read_text() == "new critical"
    assert not inside.history.exists() and not inside.critical.exists()
    assert (outside.media / _name(1)).read_bytes() == JPEG
    assert (outside.media / _name(2)).read_bytes() == b"new"
    # The emptied media folder and its parent are gone, .storage stays
    assert not Path(hass.config.path(DOMAIN)).exists()
    assert inside.history.parent.is_dir()

    # Back again: the emptied .cache folder of the integration is removed
    assert move_data(outside, inside, Path(hass.config.config_dir)) == 2
    assert inside.history.read_text() == "history"
    assert not Path(hass.config.path(CACHE_DIR, DOMAIN)).exists()


async def test_switching_moves_the_data(
    hass: HomeAssistant, options, hass_storage
) -> None:
    """Turning the option off and on moves media and stores and keeps the history."""
    inside = data_location(hass, True)
    inside.media.mkdir(parents=True)
    (inside.media / _name(1)).write_bytes(JPEG)
    hass_storage[STORAGE_KEY] = {
        "version": STORAGE_VERSION,
        "key": STORAGE_KEY,
        "data": {"entries": [_entry(1, image=media_path(_name(1)))]},
    }
    entry = await _setup(hass, {**options, CONF_INCLUDE_IN_BACKUP: False})
    hub = entry.runtime_data
    outside = data_location(hass, False)
    assert media_dir(hass) == outside.media
    assert hub.history._store.path == str(outside.history)
    assert hub.critical._store.path == str(outside.critical)
    assert (outside.media / _name(1)).read_bytes() == JPEG
    assert not inside.media.exists()
    assert str(outside.media.resolve()) in hass.config.allowlist_external_dirs
    # The file is found at the new place, so the entry stays
    assert [e["title"] for e in hub.history.entries] == ["n1"]

    hass.config_entries.async_update_entry(
        entry, options={**options, CONF_INCLUDE_IN_BACKUP: True}
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert media_dir(hass) == inside.media
    assert entry.runtime_data.history._store.path == str(inside.history)
    assert (inside.media / _name(1)).read_bytes() == JPEG
    assert [e["title"] for e in entry.runtime_data.history.entries] == ["n1"]


async def test_entries_with_missing_media_are_removed(
    hass: HomeAssistant, options, hass_storage
) -> None:
    """After a restore without media the entries of missing files leave the history."""
    folder = data_location(hass, True).media
    folder.mkdir(parents=True)
    (folder / _name(1)).write_bytes(JPEG)
    (folder / _name(4)).write_bytes(JPEG)
    hass_storage[STORAGE_KEY] = {
        "version": STORAGE_VERSION,
        "key": STORAGE_KEY,
        "data": {
            "entries": [
                _entry(1, image=media_path(_name(1))),
                _entry(2, image=media_path(_name(2))),
                _entry(
                    3,
                    image=media_path(_name(3)),
                    priority="critical",
                    notification_id="nh_x",
                ),
                _entry(
                    4,
                    image=media_path(_name(4)),
                    video=media_path("20261214_184204_0000000004.mp4"),
                ),
                _entry(5),
            ]
        },
    }
    entry = await _setup(hass, options)
    entries = {e["title"]: e for e in entry.runtime_data.history.entries}
    # n2 lost its image, n4 its clip: both go, n4's remaining image with it
    assert list(entries) == ["n1", "n3", "n5"]
    # An unconfirmed critical notification stays, only without the image
    assert entries["n3"]["image"] == ""
    await hass.async_block_till_done()
    assert sorted(p.name for p in folder.iterdir()) == [_name(1)]
