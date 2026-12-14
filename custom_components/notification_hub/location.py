"""Where the history, the critical state and the media files are stored.

With "include in backup" on (the default) they live where they always did:
the two stores in .storage and the media in notification_hub/media of the
configuration folder, so every backup contains them. Off, everything lives in
.cache/notification_hub, which Home Assistant leaves out of backups. Switching
moves the existing data to the other place.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import os
from pathlib import Path
import shutil
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import STORAGE_DIR, Store

from .const import CRITICAL_FILE, DOMAIN, HISTORY_FILE

_LOGGER = logging.getLogger(__name__)

DATA_LOCATION = f"{DOMAIN}_location"
# Left out of backups by Home Assistant (with and without Supervisor)
CACHE_DIR = ".cache"


@dataclass(frozen=True)
class DataLocation:
    """Paths of the history store, the critical store and the media folder."""

    history: Path
    critical: Path
    media: Path
    in_backup: bool


def data_location(hass: HomeAssistant, in_backup: bool) -> DataLocation:
    """Return the paths for data that is or is not saved in backups."""
    if in_backup:
        return DataLocation(
            history=Path(hass.config.path(STORAGE_DIR, HISTORY_FILE)),
            critical=Path(hass.config.path(STORAGE_DIR, CRITICAL_FILE)),
            media=Path(hass.config.path(DOMAIN, "media")),
            in_backup=True,
        )
    base = Path(hass.config.path(CACHE_DIR, DOMAIN))
    return DataLocation(
        history=base / HISTORY_FILE,
        critical=base / CRITICAL_FILE,
        media=base / "media",
        in_backup=False,
    )


def current_location(hass: HomeAssistant) -> DataLocation:
    """Return the location in use; before setup the one inside backups."""
    location: DataLocation | None = hass.data.get(DATA_LOCATION)
    return location or data_location(hass, True)


class DataStore(Store[dict[str, Any]]):
    """A Home Assistant store that writes to a file of the current location."""

    def __init__(self, hass: HomeAssistant, version: int, key: str, path: Path) -> None:
        """Initialize the store for the given file."""
        # Newer Home Assistant versions read ``path`` inside ``Store.__init__``.
        self._file = path
        super().__init__(hass, version, key)

    @property
    def path(self) -> str:
        """Return the file of this store."""
        return str(self._file)


def _move_file(source: Path, target: Path) -> None:
    """Move a file; an existing target is kept if it is the newer one."""
    if not source.is_file():
        return
    if target.exists() and target.stat().st_mtime >= source.stat().st_mtime:
        source.unlink()
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(source, target)


def _remove_empty(folder: Path, stop: Path) -> None:
    """Remove the folder and its empty parents up to (not including) stop."""
    while folder != stop and folder.is_dir():
        try:
            folder.rmdir()
        except OSError:
            return
        folder = folder.parent


def move_data(source: DataLocation, target: DataLocation, config_dir: Path) -> int:
    """Move stores and media files from one location to the other.

    Returns the number of moved media files. Runs in the executor.
    """
    _move_file(source.history, target.history)
    _move_file(source.critical, target.critical)
    moved = 0
    if source.media.is_dir():
        target.media.mkdir(parents=True, exist_ok=True)
        for path in source.media.iterdir():
            if not path.is_file():
                continue
            destination = target.media / path.name
            if destination.exists():
                path.unlink()
                continue
            shutil.move(path, destination)
            moved += 1
        _remove_empty(source.media, config_dir)
    if not source.in_backup:
        _remove_empty(source.history.parent, config_dir)
    return moved


async def async_use_location(hass: HomeAssistant, in_backup: bool) -> DataLocation:
    """Select the location, move data left at the other one and prepare it."""
    target = data_location(hass, in_backup)
    source = data_location(hass, not in_backup)
    config_dir = Path(hass.config.config_dir)

    def _prepare() -> tuple[int, str]:
        moved = move_data(source, target, config_dir)
        target.media.mkdir(parents=True, exist_ok=True)
        return moved, str(target.media.resolve())

    moved, resolved = await hass.async_add_executor_job(_prepare)
    if moved:
        _LOGGER.info(
            "Moved %s media files %s backups", moved, "into" if in_backup else "out of"
        )
    hass.data[DATA_LOCATION] = target
    # camera.record only writes to folders in allowlist_external_dirs
    hass.config.allowlist_external_dirs.add(resolved)
    return target


def missing_files(folder: Path, names: set[str]) -> set[str]:
    """Return the names of the given files that do not exist. Runs in the executor."""
    return {name for name in names if not os.path.isfile(folder / name)}
