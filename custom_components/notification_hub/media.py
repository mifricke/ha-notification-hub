"""Camera snapshots and clips, served only with authentication."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from datetime import datetime, timedelta
from http import HTTPStatus
import logging
from pathlib import Path
import re
import time

from aiohttp import web

from homeassistant.components import camera as camera_component
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.http.auth import async_sign_path
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, issue_registry as ir

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

MEDIA_URL = f"/api/{DOMAIN}/media"
# Only file names created by this integration are served
MEDIA_FILE_RE = re.compile(r"^\d{8}_\d{6}_\d{10}\.(jpg|mp4)$")
SNAPSHOT_TIMEOUT = 10
# Critical pushes wait less for the camera: the alert matters more than the image
SNAPSHOT_TIMEOUT_CRITICAL = 4
# Signatures handed to the card are renewed when less than this is left
CARD_SIGNATURE_LIFETIME = timedelta(hours=24)
PUSH_SIGNATURE_LIFETIME = timedelta(hours=24)
PRELOAD_ISSUE_PREFIX = "preload_stream_"


def media_dir(hass: HomeAssistant) -> Path:
    """Return the folder that holds snapshots and clips."""
    return Path(hass.config.path(DOMAIN, "media"))


def media_path(name: str) -> str:
    """Return the (unsigned) URL path of a media file."""
    return f"{MEDIA_URL}/{name}"


def is_own_media(path: str) -> bool:
    """Return whether a URL path points to a file served by this integration."""
    return path.startswith(f"{MEDIA_URL}/")


def media_name(path: str) -> str | None:
    """Return the file name of an own media path, or None for other paths."""
    if not path or not is_own_media(path):
        return None
    name = path.removeprefix(f"{MEDIA_URL}/").split("?", 1)[0]
    return name if MEDIA_FILE_RE.match(name) else None


async def async_delete_media(hass: HomeAssistant, names: Iterable[str]) -> int:
    """Delete the given media files; missing files are ignored."""
    folder = media_dir(hass)
    names = [n for n in names if MEDIA_FILE_RE.match(n)]

    def _delete() -> int:
        removed = 0
        for name in names:
            try:
                (folder / name).unlink()
                removed += 1
            except FileNotFoundError:
                continue
            except OSError as err:
                _LOGGER.warning("Could not delete %s: %s", name, err)
        return removed

    return await hass.async_add_executor_job(_delete) if names else 0


async def async_prepare_media_dir(hass: HomeAssistant) -> Path:
    """Create the media folder and allow camera recordings to write to it.

    ``camera.record`` only writes to folders in ``allowlist_external_dirs``;
    only this integration's own folder is added, at runtime.
    """
    folder = media_dir(hass)

    def _prepare() -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        return folder.resolve()

    resolved = await hass.async_add_executor_job(_prepare)
    hass.config.allowlist_external_dirs.add(str(resolved))
    return resolved


async def async_save_snapshot(
    hass: HomeAssistant, entity_id: str, name: str, timeout: int = SNAPSHOT_TIMEOUT
) -> bool:
    """Save a snapshot of the camera; return False if none could be taken."""
    try:
        image = await camera_component.async_get_image(hass, entity_id, timeout=timeout)
    except HomeAssistantError as err:
        _LOGGER.warning("No snapshot from %s: %s", entity_id, err)
        return False

    path = media_dir(hass) / name

    def _write() -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(image.content)

    await hass.async_add_executor_job(_write)
    return True


async def async_record_clip(
    hass: HomeAssistant, entity_id: str, name: str, duration: int, lookback: int
) -> bool:
    """Record a clip and return once the file is complete.

    ``camera.record`` returns after the recording has been written, so
    waiting for the call is how the end of the recording is detected.
    """
    path = media_dir(hass) / name
    try:
        await hass.services.async_call(
            camera_component.DOMAIN,
            "record",
            {
                "entity_id": entity_id,
                "filename": str(path),
                "duration": duration,
                "lookback": lookback,
            },
            blocking=True,
        )
    except Exception:
        _LOGGER.exception("Recording a clip from %s failed", entity_id)
        return False

    def _complete() -> bool:
        return path.is_file() and path.stat().st_size > 0

    if not await hass.async_add_executor_job(_complete):
        _LOGGER.warning("Recording from %s did not produce a file", entity_id)
        return False
    return True


async def async_preload_stream_enabled(
    hass: HomeAssistant, entity_id: str
) -> bool | None:
    """Return whether "preload stream" is on for the camera (None if unknown)."""
    prefs = hass.data.get(camera_component.DATA_CAMERA_PREFS)
    if prefs is None:
        return None
    try:
        settings = await prefs.get_dynamic_stream_settings(entity_id)
    except Exception:  # noqa: BLE001 - only used for a hint
        # The camera preferences are not a public API; without them the
        # repair hint is skipped, recording still works.
        _LOGGER.debug("Cannot read the preload stream setting of %s", entity_id)
        return None
    return bool(settings.preload_stream)


@callback
def async_remove_stale_issues(hass: HomeAssistant) -> None:
    """Remove preload stream hints of cameras that no longer exist."""
    entities = er.async_get(hass)
    for domain, issue_id in list(ir.async_get(hass).issues):
        if domain != DOMAIN or not issue_id.startswith(PRELOAD_ISSUE_PREFIX):
            continue
        entity_id = issue_id.removeprefix(PRELOAD_ISSUE_PREFIX)
        if entities.async_get(entity_id) is None and hass.states.get(entity_id) is None:
            ir.async_delete_issue(hass, DOMAIN, issue_id)


async def async_check_preload_stream(hass: HomeAssistant, entity_id: str) -> None:
    """Show a repair hint if lookback needs "preload stream" for this camera.

    The setting is never changed automatically.
    """
    enabled = await async_preload_stream_enabled(hass, entity_id)
    issue_id = f"{PRELOAD_ISSUE_PREFIX}{entity_id}"
    if enabled is False:
        state = hass.states.get(entity_id)
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="preload_stream",
            translation_placeholders={
                "camera": state.name if state else entity_id,
                "entity_id": entity_id,
            },
        )
    elif enabled:
        ir.async_delete_issue(hass, DOMAIN, issue_id)


def external_base_url(configured: str | None) -> str | None:
    """Return the configured base URL for absolute push image URLs, if any."""
    return configured.rstrip("/") if configured else None


def sign_for_push(hass: HomeAssistant, path: str, lifetime: timedelta) -> str:
    """Return a signed path the companion app can load without a session."""
    return async_sign_path(hass, path, lifetime, use_content_user=True)


class CardSigner:
    """Signs media paths for one websocket connection and keeps them stable.

    The card rebuilds an entry when its HTML changes, which would stop a
    playing video. A signature is therefore reused until it is close to
    expiry instead of being created anew for every update.
    """

    def __init__(self, hass: HomeAssistant, refresh_token_id: str | None) -> None:
        """Initialize the signer."""
        self.hass = hass
        self.refresh_token_id = refresh_token_id
        self._cache: dict[str, tuple[str, float]] = {}

    def sign(self, path: str) -> str:
        """Return a signed path for own media, other paths unchanged."""
        if not path or not is_own_media(path):
            return path
        now = time.time()
        cached = self._cache.get(path)
        if cached and cached[1] - now > CARD_SIGNATURE_LIFETIME.total_seconds() / 2:
            return cached[0]
        signed = async_sign_path(
            self.hass,
            path,
            CARD_SIGNATURE_LIFETIME,
            refresh_token_id=self.refresh_token_id,
        )
        self._cache[path] = (signed, now + CARD_SIGNATURE_LIFETIME.total_seconds())
        return signed

    def sign_entries(self, entries: list[dict]) -> list[dict]:
        """Return the entries with signed image and video paths."""
        result = []
        for entry in entries:
            entry = dict(entry)
            for key in ("image", "video"):
                if entry.get(key):
                    entry[key] = self.sign(entry[key])
            result.append(entry)
        return result


async def async_cleanup_media(
    hass: HomeAssistant, max_age_days: int, keep: Collection[str] = ()
) -> list[str]:
    """Delete snapshots and clips older than the given number of days.

    Files named in ``keep`` stay. Returns the names of the deleted files.
    """
    folder = media_dir(hass)
    cutoff = time.time() - max_age_days * 86400

    def _cleanup() -> list[str]:
        if not folder.is_dir():
            return []
        removed: list[str] = []
        for path in folder.iterdir():
            if not path.is_file():
                continue
            if not (MEDIA_FILE_RE.match(path.name) or path.name.endswith(".tmp")):
                continue
            if path.name in keep:
                continue
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed.append(path.name)
            except OSError as err:
                _LOGGER.warning("Could not delete %s: %s", path, err)
        return removed

    removed = await hass.async_add_executor_job(_cleanup)
    if removed:
        _LOGGER.info(
            "Deleted %s media files older than %s days", len(removed), max_age_days
        )
    return removed


class MediaView(HomeAssistantView):
    """Serve snapshots and clips to authenticated users or signed requests."""

    url = f"{MEDIA_URL}/{{name}}"
    name = f"api:{DOMAIN}:media"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the view."""
        self.hass = hass

    async def get(self, request: web.Request, name: str) -> web.StreamResponse:
        """Return the file; FileResponse handles range requests for video."""
        if not MEDIA_FILE_RE.match(name):
            return web.Response(status=HTTPStatus.NOT_FOUND)
        path = media_dir(self.hass) / name
        if not await self.hass.async_add_executor_job(path.is_file):
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.FileResponse(
            path, headers={"Cache-Control": "private, max-age=86400"}
        )


def file_stamp(moment: datetime) -> str:
    """Return the time part of a media file name."""
    return moment.strftime("%Y%m%d_%H%M%S")
