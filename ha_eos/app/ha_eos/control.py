"""From plan to action: what the home battery should do right now.

EOS plans, it never switches. This module reduces the plan to one of four
actions and, if the user asked for it, carries the action out through evcc.
Actions through Home Assistant entities are carried out by the integration,
which lives inside Home Assistant and can watch over them.

The stages: "off" shows the action only, "dry_run" additionally records every
change it would make, "active" really switches.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from . import eos_config, planview
from .runtime import ControlState, Runtime

log = logging.getLogger("ha_eos.control")

ACTIONS = ("normal", "hold", "charge", "discharge")
STAGES = ("off", "dry_run", "active")

# EOS battery operation mode -> action. Checked against the optimizer of EOS
# 0.4.0rc6 (optimization/solution.py, battery_controls): NON_EXPORT charges from
# PV with a discharge ceiling of zero, IDLE neither charges nor discharges.
BATTERY_ACTIONS = {
    "self_consumption": "normal",
    "non_export": "hold",
    "idle": "hold",
    "forced_charge": "charge",
    "grid_support_export": "discharge",
}
# What to do instead when the wanted action cannot be carried out.
FALLBACK = {
    "normal": ("normal",),
    "hold": ("hold", "normal"),
    "charge": ("charge", "hold", "normal"),
    "discharge": ("discharge", "normal"),
}
EVCC_MODES = {"normal": "normal", "hold": "holddischarge", "charge": "charge",
              "discharge": "discharge"}
# A plan older than this is not followed any more: back to normal operation.
STALE_AFTER = timedelta(minutes=20)

EVCC_CANDIDATES = (
    "http://49686a9f-evcc:7070",   # the evcc add-on, reached by its add-on host name
    "http://homeassistant:7070",   # evcc on the Home Assistant host
    "http://172.30.32.1:7070",
    "http://evcc:7070",
    "http://127.0.0.1:7070",
)


class EvccError(Exception):
    """Raised with a text key: evcc_unreachable, evcc_auth, evcc_http."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


class Evcc:
    """The three evcc calls the control needs."""

    def __init__(self, url: str, timeout: float = 5) -> None:
        self.url = url.rstrip("/")
        self._client = httpx.AsyncClient(base_url=self.url, timeout=timeout)

    async def close(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, path: str) -> Any:
        try:
            response = await self._client.request(method, path)
        except httpx.HTTPError as err:
            raise EvccError("evcc_unreachable", str(err) or type(err).__name__) from err
        if response.status_code in (401, 403):
            raise EvccError("evcc_auth", f"HTTP {response.status_code}")
        if response.status_code >= 400:
            raise EvccError("evcc_http", f"HTTP {response.status_code} {response.text[:200]}")
        try:
            body = response.json()
        except ValueError as err:
            raise EvccError("evcc_http", "no JSON answer") from err
        # Older evcc versions wrap every answer in {"result": ...}.
        return body["result"] if isinstance(body, dict) and set(body) == {"result"} else body

    async def state(self) -> dict[str, Any]:
        state = await self._request("GET", "/api/state")
        if not isinstance(state, dict):
            raise EvccError("evcc_http", "unexpected answer")
        return state

    async def set_mode(self, action: str) -> None:
        """Take over the battery. evcc drops this by itself after 60 seconds."""
        await self._request("POST", f"/api/batterymode/{EVCC_MODES[action]}")

    async def release(self) -> None:
        """Hand the battery back to evcc."""
        await self._request("DELETE", "/api/batterymode")


def evcc_battery(state: dict[str, Any]) -> dict[str, Any]:
    """What evcc says about the home battery: is there one, can it be controlled?"""
    battery = state.get("battery")
    devices = battery.get("devices") if isinstance(battery, dict) else battery
    devices = [d for d in devices or [] if isinstance(d, dict)]
    controllable = [d for d in devices if d.get("controllable")]
    modes: list[str] = []
    for device in controllable:
        for mode in device.get("modes") or []:
            if mode not in modes:
                modes.append(mode)
    actions = [action for action, mode in EVCC_MODES.items() if mode in modes]
    if controllable and not modes:
        # Versions that do not list the modes: these three are the common ground.
        actions = ["normal", "hold", "charge"]
    return {
        "version": state.get("version"),
        "batteries": len(devices),
        "controllable": bool(controllable),
        "titles": [d.get("title") or d.get("name") or "" for d in devices],
        "actions": actions,
    }


async def probe_evcc(url: str) -> dict[str, Any]:
    """Read-only check of an evcc address. Raises EvccError."""
    evcc = Evcc(url, timeout=3)
    try:
        return evcc_battery(await evcc.state())
    finally:
        await evcc.close()


async def detect_evcc() -> dict[str, Any] | None:
    """Look for evcc at the usual addresses. Returns {"url", "battery"} or None."""

    async def attempt(url: str) -> dict[str, Any] | None:
        try:
            return {"url": url, "battery": await probe_evcc(url)}
        except EvccError:
            return None

    for found in await asyncio.gather(*(attempt(url) for url in EVCC_CANDIDATES)):
        if found:
            return found
    return None


def settings(answers: dict[str, Any]) -> dict[str, Any]:
    """The control answers, or "nothing configured" without a battery."""
    control = answers.get("control") or {}
    if not eos_config.has(answers, "has_battery") or control.get("route") not in ("evcc", "ha"):
        # Nothing is carried out, so nothing limits what can be shown.
        return {"route": "none", "stage": "off", "supported": list(ACTIONS)}
    if control["route"] == "evcc":
        supported = control.get("supported") or ["normal", "hold", "charge"]
    else:
        supported = [a for a in ACTIONS if control.get(f"action_{a}")]
    stage = control.get("stage") if control.get("stage") in STAGES else "off"
    return {**control, "stage": stage, "supported": supported}


def resolve(action: str, supported: list[str]) -> str:
    """The nearest action that can be carried out."""
    return next((a for a in FALLBACK[action] if a in supported), "normal")


def wanted(runtime: Runtime, now: datetime) -> tuple[str, str | None, str | None]:
    """(action, EOS mode, reason) for the home battery at this moment.

    Without a fresh plan the answer is always "normal": a battery that stays
    locked because the planner went away is worse than one that just runs.
    """
    if runtime.plan is None or runtime.plan_at is None:
        return "normal", None, "no_plan"
    if now - runtime.plan_at > STALE_AFTER:
        return "normal", None, "stale"
    battery = next((d for d in planview.devices(runtime.plan, now)
                    if d["kind"] == "battery"), None)
    if not battery or not battery["mode"]:
        return "normal", None, "no_plan"
    return BATTERY_ACTIONS.get(battery["mode"], "normal"), battery["mode"], None


def decide(runtime: Runtime, answers: dict[str, Any], now: datetime) -> ControlState:
    """Update the control state from plan and settings. Sends nothing."""
    state, config = runtime.control, settings(answers)
    action, mode, reason = wanted(runtime, now)
    action = resolve(action, config["supported"])
    changed = (action, config["stage"], config["route"]) != (state.action, state.stage, state.route)
    state.mode, state.reason = mode, reason
    if changed or state.since is None:
        state.action, state.stage, state.route, state.since = (
            action, config["stage"], config["route"], now)
        if config["route"] != "none" and config["stage"] != "off":
            state.log.appendleft({"at": now.isoformat(), "action": action, "mode": mode,
                                  "reason": reason, "stage": config["stage"],
                                  "route": config["route"]})
    return state


async def carry_out(runtime: Runtime, answers: dict[str, Any], evcc: Evcc | None) -> None:
    """Send the decided action to evcc, if that is our job right now."""
    state = runtime.control
    ours = state.route == "evcc" and state.stage == "active" and evcc is not None
    try:
        if ours and state.action != "normal":
            # evcc forgets an external mode after 60 seconds, so it is sent every round.
            await evcc.set_mode(state.action)
            state.holding, state.applied, state.error = True, True, None
        elif state.holding and evcc is not None:
            # "Normal" means: evcc decides again, including its own rules such as
            # "do not discharge the battery while fast charging".
            await evcc.release()
            state.holding, state.applied, state.error = False, (True if ours else None), None
        else:
            state.applied, state.error = (True if ours else None), None
    except EvccError as err:
        state.applied, state.error = False, str(err)
        log.warning("evcc did not take the battery mode: %s", err)


def view(runtime: Runtime, answers: dict[str, Any]) -> dict[str, Any]:
    """The control state for the assistant and the integration."""
    state, config = runtime.control, settings(answers)
    return {
        "route": state.route,
        "stage": state.stage,
        "action": state.action,
        "mode": state.mode,
        "reason": state.reason,
        "since": state.since.isoformat() if state.since else None,
        "applied": state.applied,
        "error": state.error,
        "supported": config["supported"],
        "entities": {a: config.get(f"action_{a}") for a in ACTIONS
                     if config["route"] == "ha" and config.get(f"action_{a}")},
        "log": list(state.log),
    }


async def run_forever(runtime: Runtime, store: Any, interval: int) -> None:
    """Background loop. On the way out the battery is handed back to evcc."""
    evcc: Evcc | None = None
    try:
        while True:
            try:
                answers = store.load()["answers"]
                url = settings(answers).get("evcc_url") if settings(answers)["route"] == "evcc" else None
                if evcc is not None and evcc.url != (url or "").rstrip("/"):
                    if runtime.control.holding:
                        await carry_out_release(runtime, evcc)
                    await evcc.close()
                    evcc = None
                if evcc is None and url:
                    evcc = Evcc(url)
                decide(runtime, answers, datetime.now(timezone.utc))
                await carry_out(runtime, answers, evcc)
            except Exception:  # keep the loop alive
                log.exception("control round crashed")
            await asyncio.sleep(interval)
    finally:
        if evcc is not None:
            if runtime.control.holding:
                await carry_out_release(runtime, evcc)
            await evcc.close()


async def carry_out_release(runtime: Runtime, evcc: Evcc) -> None:
    try:
        await asyncio.wait_for(evcc.release(), 5)
    except (EvccError, asyncio.TimeoutError) as err:
        log.warning("could not hand the battery back to evcc: %s", err)
    runtime.control.holding = False
