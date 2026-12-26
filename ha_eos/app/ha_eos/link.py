"""The add-on's side of the Home Assistant integration.

The integration ships inside the add-on image, so both always match. On the
user's request it is copied into Home Assistant's custom_components folder and
announced through the Supervisor, which makes Home Assistant offer it for
setup. It then talks to the add-on with a token only the two of them know.
"""

from __future__ import annotations

import json
import logging
import secrets
import shutil
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from .runtime import Runtime
from .settings import Settings

log = logging.getLogger("ha_eos.link")

DOMAIN = "ha_eos"
MARKER = ".installed_by_addon"  # only folders with this file are updated or removed
SEEN_WITHIN = timedelta(minutes=3)


class LinkError(Exception):
    """Raised with a text key, see translations "link_errors"."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


def _version(folder: Path) -> str | None:
    try:
        return str(json.loads((folder / "manifest.json").read_text("utf-8"))["version"])
    except (OSError, ValueError, KeyError):
        return None


class Link:
    def __init__(self, settings: Settings, store: Any, runtime: Runtime) -> None:
        self._settings = settings
        self._store = store
        self._runtime = runtime
        self._target = settings.ha_config_dir / "custom_components" / DOMAIN

    # ---------------------------------------------------------------- token

    def token(self) -> str:
        data = self._store.load()
        if not data["integration"].get("token"):
            data["integration"]["token"] = secrets.token_urlsafe(32)
            self._store.save(data)
        return data["integration"]["token"]

    def allows(self, header: str | None) -> bool:
        token = self._store.load()["integration"].get("token")
        given = (header or "").removeprefix("Bearer ").strip()
        return bool(token) and secrets.compare_digest(given.encode(), token.encode())

    def seen(self, version: str | None) -> None:
        self._runtime.integration_seen = datetime.now(timezone.utc)
        self._runtime.integration_version = version or None

    # --------------------------------------------------------------- status

    def status(self) -> dict[str, Any]:
        data = self._store.load()["integration"]
        bundled, installed = _version(self._settings.integration_src), _version(self._target)
        seen = self._runtime.integration_seen
        connected = bool(seen and datetime.now(timezone.utc) - seen < SEEN_WITHIN)
        running = self._runtime.integration_version if connected else None
        return {
            "possible": bundled is not None and self._settings.ha_config_dir.is_dir(),
            "addon": self._settings.addon,
            "enabled": bool(data["enabled"]),
            "bundled": bundled,
            "installed": installed,
            "foreign": self._target.exists() and not (self._target / MARKER).exists(),
            "connected": connected,
            "running": running,
            "step": self._step(data, installed, connected, running),
        }

    @staticmethod
    def _step(data: dict[str, Any], installed: str | None, connected: bool,
              running: str | None) -> str:
        """Where the user stands: install, restart, confirm or connected."""
        if installed is None or not data["enabled"]:
            return "install"
        if connected:
            # Home Assistant loads integrations at start only, so after an add-on
            # update it keeps running the old copy until it is restarted.
            return "restart" if running and running != installed else "connected"
        return "restart" if data.get("phase") != "restarted" else "confirm"

    def mark_restarted(self) -> None:
        data = self._store.load()
        data["integration"]["phase"] = "restarted"
        self._store.save(data)

    def update_pending(self) -> bool:
        status = self.status()
        return status["connected"] and status["step"] == "restart"

    # -------------------------------------------------------------- install

    def install(self, force: bool = False) -> None:
        """Copy the integration into Home Assistant's configuration folder."""
        source = self._settings.integration_src
        if _version(source) is None:
            raise LinkError("no_bundle")
        if not self._settings.ha_config_dir.is_dir():
            raise LinkError("no_config_dir", str(self._settings.ha_config_dir))
        if self._target.exists() and not (self._target / MARKER).exists() and not force:
            raise LinkError("foreign")
        staging = self._target.with_name(DOMAIN + ".new")
        try:
            self._target.parent.mkdir(parents=True, exist_ok=True)
            shutil.rmtree(staging, ignore_errors=True)
            shutil.copytree(source, staging,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            (staging / MARKER).write_text(
                "Installed and kept up to date by the HA-EOS add-on.\n", "utf-8")
            shutil.rmtree(self._target, ignore_errors=True)
            staging.rename(self._target)
        except OSError as err:
            shutil.rmtree(staging, ignore_errors=True)
            raise LinkError("copy_failed", str(err)) from err
        data = self._store.load()
        data["integration"]["enabled"] = True
        data["integration"]["phase"] = "installed"
        self._store.save(data)

    def update_if_managed(self) -> bool:
        """After an add-on update: bring a copy we installed to the new version."""
        if not self._store.load()["integration"]["enabled"]:
            return False
        bundled = _version(self._settings.integration_src)
        if bundled is None or not (self._target / MARKER).exists():
            return False
        if _version(self._target) == bundled:
            return False
        try:
            self.install()
        except LinkError as err:
            log.warning("could not update the integration: %s", err)
            return False
        log.info("integration files updated to %s, Home Assistant needs a restart", bundled)
        return True

    def remove(self) -> None:
        if self._target.exists() and not (self._target / MARKER).exists():
            raise LinkError("foreign")
        shutil.rmtree(self._target, ignore_errors=True)
        data = self._store.load()
        data["integration"]["enabled"] = False
        self._store.save(data)

    # ------------------------------------------------------------ discovery

    async def _supervisor(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        async with httpx.AsyncClient(base_url=self._settings.supervisor_url, timeout=15) as client:
            response = await client.request(
                method, path, json=body,
                headers={"Authorization": f"Bearer {self._settings.supervisor_token}"})
        if response.status_code >= 400:
            raise LinkError("supervisor", f"HTTP {response.status_code} {response.text[:200]}")
        return (response.json() or {}).get("data") if response.content else None

    async def announce(self) -> bool:
        """Tell Home Assistant where the add-on is. It then offers the setup."""
        if not self._settings.addon or not self._store.load()["integration"]["enabled"]:
            return False
        config = {"host": socket.gethostname(), "port": self._settings.port, "token": self.token()}
        try:
            answer = await self._supervisor("POST", "/discovery",
                                            {"service": DOMAIN, "config": config})
        except (LinkError, httpx.HTTPError) as err:
            log.warning("could not announce the add-on to Home Assistant: %s", err)
            return False
        data = self._store.load()
        data["integration"]["discovery"] = (answer or {}).get("uuid")
        self._store.save(data)
        return True

    async def withdraw(self) -> None:
        uuid = self._store.load()["integration"].get("discovery")
        if not uuid or not self._settings.addon:
            return
        try:
            await self._supervisor("DELETE", f"/discovery/{uuid}")
        except (LinkError, httpx.HTTPError) as err:
            log.warning("could not withdraw the announcement: %s", err)
        data = self._store.load()
        data["integration"]["discovery"] = None
        self._store.save(data)
