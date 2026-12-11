"""Minimal async client for the EOS REST API.

Adapted from dr-apple/eos-ha (custom_components/eos_ha/api.py, MIT License,
Copyright (c) 2026 dr-apple): same calls, httpx instead of aiohttp.
"""

from __future__ import annotations

from typing import Any

import httpx

RUN_TIMEOUT = 240  # seconds; an optimization run can take a while on small hosts
_UNSET: Any = object()


class EosError(Exception):
    """Raised when EOS cannot be reached or returns an error."""


class EosApi:
    """Talk to one EOS server."""

    def __init__(self, base_url: str) -> None:
        self._client = httpx.AsyncClient(base_url=base_url.rstrip("/"))

    async def close(self) -> None:
        await self._client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        timeout: float = 20,
        json_body: Any = _UNSET,
        params: dict[str, Any] | None = None,
        none_on_404: bool = False,
    ) -> Any:
        kwargs: dict[str, Any] = {"timeout": timeout, "params": params}
        if json_body is not _UNSET:
            kwargs["json"] = json_body
        try:
            response = await self._client.request(method, path, **kwargs)
        except httpx.HTTPError as err:
            raise EosError(f"EOS not reachable: {err or type(err).__name__}") from err
        if response.status_code == 404 and none_on_404:
            return None
        if response.status_code >= 400:
            try:
                problem = response.json()
                detail = problem.get("detail") or problem.get("title")
            except ValueError:
                detail = response.text
            raise EosError(f"HTTP {response.status_code}: {detail}")
        if not response.content:
            return None  # e.g. empty body from PUT imports
        return response.json()

    async def health(self) -> dict[str, Any]:
        """Return the health document, raises EosError if EOS is not reachable."""
        return await self._request("GET", "/v1/health", timeout=5)

    async def get_config(self, path: str = "") -> Any:
        return await self._request("GET", f"/v1/config/{path}" if path else "/v1/config")

    async def put_config(self, path: str, value: Any) -> None:
        """Write one configuration value, e.g. path 'devices/inverters'."""
        await self._request("PUT", f"/v1/config/{path}", json_body=value)

    async def put_measurement(self, key: str, value: float, when_iso: str) -> None:
        """Write one measured value, e.g. key 'battery1-soc-factor' with value 0.42."""
        await self._request(
            "PUT",
            "/v1/measurement/value",
            params={"datetime": when_iso, "key": key, "value": value},
        )

    async def plan(self) -> dict[str, Any] | None:
        """Latest energy management plan, None if no plan exists yet."""
        return await self._request("GET", "/v1/energy-management/plan", none_on_404=True)

    async def solution(self) -> dict[str, Any] | None:
        """Latest optimization solution, None if none exists yet."""
        return await self._request(
            "GET", "/v1/energy-management/optimization/solution", none_on_404=True
        )

    async def run(self, body: dict[str, Any] | None = None) -> Any:
        """Start an optimization run and wait for it.

        The body carries values that only hold for this run, e.g. vehicle_available.
        """
        return await self._request(
            "POST", "/v1/energy-management/run", timeout=RUN_TIMEOUT, json_body=body or {}
        )

    async def control_slots(self) -> int:
        """Number of time slots one plan covers."""
        hours = await self.get_config("optimization/horizon_hours")
        seconds = await self.get_config("optimization/interval_sec")
        return int(float(hours) * 3600 // float(seconds))
