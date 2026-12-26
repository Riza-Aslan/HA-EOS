"""Client for the HA-EOS add-on."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp


class EosAddonError(Exception):
    """The add-on did not answer or refused."""


class EosAddonAuthError(EosAddonError):
    """The add-on does not accept the token."""


class EosAddonClient:
    def __init__(self, session: aiohttp.ClientSession, url: str, token: str, version: str) -> None:
        self._session = session
        self._url = url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}", "X-HA-EOS-Integration": version}

    async def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        try:
            async with self._session.request(
                method, f"{self._url}/integration/{path}", json=body, headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=20),
            ) as response:
                if response.status == 401:
                    raise EosAddonAuthError("The HA-EOS add-on does not accept the token")
                if response.status >= 400:
                    raise EosAddonError(await self._reason(response))
                return await response.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise EosAddonError(f"HA-EOS add-on not reachable: {err or type(err).__name__}") from err

    @staticmethod
    async def _reason(response: aiohttp.ClientResponse) -> str:
        try:
            body = await response.json()
        except (aiohttp.ClientError, ValueError):
            return f"HA-EOS add-on answered HTTP {response.status}"
        detail = body.get("code") or body.get("eos_error") or body.get("errors") or body
        return f"HA-EOS add-on refused (HTTP {response.status}): {detail}"

    async def state(self) -> dict[str, Any]:
        return await self._request("GET", "state")

    async def replan(self) -> None:
        await self._request("POST", "replan")

    async def set_stage(self, stage: str) -> None:
        await self._request("POST", "control", {"stage": stage})

    async def set_ev(self, **values: Any) -> None:
        await self._request("POST", "ev", values)
