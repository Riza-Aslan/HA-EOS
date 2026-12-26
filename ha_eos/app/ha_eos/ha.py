"""Read access to Home Assistant: states, registries, energy dashboard.

Inside the add-on this goes through the Supervisor proxy with SUPERVISOR_TOKEN.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx
from websockets.asyncio.client import connect

CACHE_SECONDS = 30


class HaError(Exception):
    """Raised when Home Assistant cannot be reached or refuses the request."""


class HaApi:
    def __init__(self, url: str, ws_url: str, token: str) -> None:
        self._ws_url = ws_url
        self._token = token
        self._client = httpx.AsyncClient(
            base_url=url, headers={"Authorization": f"Bearer {token}"}, timeout=20
        )
        self._cache: dict[str, tuple[float, Any]] = {}
        self._lock = asyncio.Lock()

    @property
    def configured(self) -> bool:
        return bool(self._token)

    async def close(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str) -> Any:
        if not self.configured:
            raise HaError("no Home Assistant token")
        try:
            response = await self._client.get(path)
        except httpx.HTTPError as err:
            raise HaError(f"Home Assistant not reachable: {err or type(err).__name__}") from err
        if response.status_code >= 400:
            raise HaError(f"Home Assistant answered HTTP {response.status_code}")
        return response.json()

    async def _send(self, method: str, path: str, body: dict[str, Any] | None = None) -> int:
        try:
            response = await self._client.request(method, path, json=body)
        except httpx.HTTPError as err:
            raise HaError(f"Home Assistant not reachable: {err or type(err).__name__}") from err
        if response.status_code >= 400 and not (method == "DELETE" and response.status_code == 404):
            raise HaError(f"Home Assistant answered HTTP {response.status_code}")
        return response.status_code

    async def _post(self, path: str, body: dict[str, Any]) -> None:
        await self._send("POST", path, body)

    async def _ws(self, commands: list[dict[str, Any]]) -> list[Any]:
        """Run websocket commands on one connection. Failed commands yield None."""
        if not self.configured:
            raise HaError("no Home Assistant token")
        try:
            async with connect(self._ws_url, max_size=64 * 1024 * 1024, open_timeout=10) as ws:
                await asyncio.wait_for(ws.recv(), 10)  # auth_required
                await ws.send(json.dumps({"type": "auth", "access_token": self._token}))
                if json.loads(await asyncio.wait_for(ws.recv(), 10)).get("type") != "auth_ok":
                    raise HaError("Home Assistant refused the token")
                results: list[Any] = []
                for number, command in enumerate(commands, start=1):
                    await ws.send(json.dumps({"id": number, **command}))
                    while True:
                        message = json.loads(await asyncio.wait_for(ws.recv(), 30))
                        if message.get("id") == number and message.get("type") == "result":
                            results.append(message.get("result") if message.get("success") else None)
                            break
                return results
        except HaError:
            raise
        except Exception as err:  # connection, timeout, protocol
            raise HaError(f"Home Assistant websocket failed: {err or type(err).__name__}") from err

    async def _cached(self, key: str, loader: Any) -> Any:
        async with self._lock:
            hit = self._cache.get(key)
            if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
                return hit[1]
            value = await loader()
            self._cache[key] = (time.monotonic(), value)
            return value

    def forget(self) -> None:
        """Drop cached answers, so the next read is fresh."""
        self._cache.clear()

    async def core_config(self) -> dict[str, Any]:
        """Location, time zone, currency of the Home Assistant instance."""
        return await self._cached("config", lambda: self._get("/config"))

    async def states(self) -> list[dict[str, Any]]:
        return await self._cached("states", lambda: self._get("/states"))

    async def state(self, entity_id: str) -> dict[str, Any] | None:
        for entity in await self.states():
            if entity.get("entity_id") == entity_id:
                return entity
        return None

    async def set_state(self, entity_id: str, state: str, attributes: dict[str, Any]) -> None:
        await self._post(f"/states/{entity_id}", {"state": state, "attributes": attributes})

    async def remove_state(self, entity_id: str) -> None:
        """Remove a state that was written with set_state. Missing is fine."""
        await self._send("DELETE", f"/states/{entity_id}")
        self._cache.pop("states", None)

    async def call_service(self, domain: str, service: str, data: dict[str, Any] | None = None) -> None:
        await self._post(f"/services/{domain}/{service}", data or {})

    async def registry(self) -> dict[str, Any]:
        """Entity, device and area names plus the energy dashboard settings."""

        async def load() -> dict[str, Any]:
            entities, devices, areas, energy = await self._ws(
                [
                    {"type": "config/entity_registry/list"},
                    {"type": "config/device_registry/list"},
                    {"type": "config/area_registry/list"},
                    {"type": "energy/get_prefs"},
                ]
            )
            return {
                "entities": {e["entity_id"]: e for e in entities or []},
                "devices": {d["id"]: d for d in devices or []},
                "areas": {a["area_id"]: a for a in areas or []},
                "energy": energy or {},
            }

        return await self._cached("registry", load)


def energy_suggestions(prefs: dict[str, Any]) -> dict[str, list[str]]:
    """Entities the user already picked for the Home Assistant energy dashboard."""
    found: dict[str, list[str]] = {"grid_import": [], "grid_export": [], "pv_production": []}

    def add(kind: str, entity_id: Any) -> None:
        if isinstance(entity_id, str) and entity_id and entity_id not in found[kind]:
            found[kind].append(entity_id)

    for source in prefs.get("energy_sources") or []:
        kind = source.get("type")
        if kind == "grid":
            add("grid_import", source.get("stat_energy_from"))
            add("grid_export", source.get("stat_energy_to"))
            for flow in source.get("flow_from") or []:  # format before 2026
                add("grid_import", flow.get("stat_energy_from"))
            for flow in source.get("flow_to") or []:
                add("grid_export", flow.get("stat_energy_to"))
        elif kind == "solar":
            add("pv_production", source.get("stat_energy_from"))
    return found
