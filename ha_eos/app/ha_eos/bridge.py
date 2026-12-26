"""Carry values between Home Assistant and EOS.

Home Assistant -> EOS: battery state of charge and meter readings, converted to
the units EOS expects. EOS -> Home Assistant: the current plan as sensors.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from . import eos_config, parse, units
from .eos_api import EosApi, EosError
from .ha import HaApi, HaError
from .runtime import Runtime

log = logging.getLogger("ha_eos.bridge")

# A state of charge that drops from a real value to exactly zero is almost
# always a sensor that lost its source for a moment. It is held back for this
# many rounds; if it stays at zero, it is believed.
ZERO_GLITCH_FROM = 0.03
ZERO_GLITCH_ROUNDS = 2


def plausible(runtime: Runtime, key: str, kind: str, value: float) -> bool:
    """Should this value go to EOS? Remembers what it saw."""
    if kind == "soc" and value == 0 and runtime.last_values.get(key, 0) >= ZERO_GLITCH_FROM:
        runtime.zero_rounds[key] = runtime.zero_rounds.get(key, 0) + 1
        if runtime.zero_rounds[key] <= ZERO_GLITCH_ROUNDS:
            return False
    runtime.zero_rounds.pop(key, None)
    runtime.last_values[key] = value
    return True


def measurement_sources(answers: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(entity_id, kind, EOS measurement key) for everything the user picked."""
    sources: list[tuple[str, str, str]] = []
    if eos_config.has(answers, "has_battery"):
        soc_entity = (answers.get("battery") or {}).get("soc_entity")
        if soc_entity:
            sources.append((soc_entity, "soc", eos_config.SOC_KEY))
    car_soc = eos_config.ev_answers(answers).get("ev_soc_entity")
    if car_soc:
        sources.append((car_soc, "soc", eos_config.EV_SOC_KEY))
    for step, field, _ in eos_config.METER_FIELDS.values():
        for entity_id in (answers.get(step) or {}).get(field) or []:
            sources.append((entity_id, "energy", eos_config.meter_key(entity_id)))
    return sources


async def push_measurements(ha: HaApi, eos: EosApi, answers: dict[str, Any],
                            runtime: Runtime) -> list[dict[str, Any]]:
    """Send the current values to EOS. Returns one report line per source."""
    report = []
    now = datetime.now(timezone.utc).isoformat()
    for entity_id, kind, key in measurement_sources(answers):
        entity = await ha.state(entity_id)
        value = units.convert(kind, entity) if entity else None
        line = {"entity_id": entity_id, "key": key, "value": value, "sent": False}
        # Unusable states are skipped, so EOS never sees "unavailable".
        if value is not None and not plausible(runtime, key, kind, value):
            line["held_back"] = True
        elif value is not None:
            try:
                await eos.put_measurement(key, value, now)
                line["sent"] = True
            except EosError as err:
                line["error"] = str(err)
        report.append(line)
    return report


async def prepare_run(ha: HaApi, eos: EosApi, answers: dict[str, Any]) -> dict[str, Any]:
    """Things only this run knows. Returns the body for the EOS run request.

    Moves the car's "ready by" moment to the next day once it has passed, and
    tells EOS whether the car is plugged in. EOS has no setting for "plugged in",
    it only takes it with a run request; without it the car counts as always there.
    """
    car = eos_config.ev_answers(answers)
    if not car:
        return {}
    deadline = eos_config.next_deadline(car["ready_by"], datetime.now().astimezone())
    current = await eos.get_config(eos_config.EV_DEADLINE_PATH)
    if not current or datetime.fromisoformat(current) != datetime.fromisoformat(deadline):
        await eos.put_config(eos_config.EV_DEADLINE_PATH, deadline)
    plug_entity = car.get("ev_plugged_entity")
    if not plug_entity or not ha.configured:
        return {}
    entity = await ha.state(plug_entity)
    plugged = units.plugged(entity) if entity else None
    if plugged is None:
        return {}  # unknown: plan as if plugged in, like EOS does by itself
    # Only "now" is known. Unplugged means: leave the car out of this plan.
    # EOS wants exactly one value per slot.
    return {"vehicle_available": {eos_config.EV_ID: [plugged] * await eos.control_slots()}}


async def plan_once(ha: HaApi, eos: EosApi, store: Any, runtime: Runtime) -> list[dict[str, Any]]:
    """One full round: values to EOS, plan, result to Home Assistant."""
    async with runtime.run_lock:
        async with runtime.config_lock:
            # Read here, not earlier: a setting changed a moment ago must not be
            # overwritten with what this round saw before it waited.
            answers = store.load()["answers"]
            report = await push_measurements(ha, eos, answers, runtime) if ha.configured else []
            body = await prepare_run(ha, eos, answers)
        await eos.run(body)  # can take a while; settings may be saved meanwhile
        runtime.plan, runtime.solution = await eos.plan(), await eos.solution()
        runtime.plan_at = datetime.now(timezone.utc)
        # The plan as simple states, unless the integration is in use: it brings
        # proper entities for the same thing.
        if ha.configured and not store.load()["integration"]["enabled"]:
            await publish_plan(ha, runtime.plan)
        return report


def plain_sensor_id(actuator: str) -> str:
    return "sensor.ha_eos_" + "".join(c if c.isalnum() else "_" for c in actuator.lower()) + "_mode"


async def remove_plain_sensors(ha: HaApi, plan: dict[str, Any] | None) -> None:
    """Take the simple states away, so the integration's entities get their names."""
    for actuator in parse.actuator_states(plan, datetime.now(timezone.utc)):
        try:
            await ha.remove_state(plain_sensor_id(actuator))
        except HaError as err:
            log.warning("could not remove %s: %s", plain_sensor_id(actuator), err)


async def hold_eos_timer(eos: EosApi) -> None:
    """Stop EOS from planning on its own clock.

    HA-EOS starts every run itself: only then the fresh values from Home Assistant
    and the plug state of the car are part of the plan, and EOS does not fill the
    log with failed runs while the setup is still open.
    """
    if await eos.get_config("ems/mode") != "DISABLED":
        await eos.put_config("ems/mode", "DISABLED")


async def publish_plan(ha: HaApi, plan: dict[str, Any] | None) -> int:
    """Write one sensor per controlled device with what EOS wants right now."""
    states = parse.actuator_states(plan, datetime.now(timezone.utc))
    for actuator, slot in states.items():
        current, upcoming = slot["current"] or {}, slot["next"] or {}
        await ha.set_state(
            plain_sensor_id(actuator),
            str(current.get("operation_mode_id") or "unknown").lower(),
            {
                "friendly_name": f"EOS {actuator} mode",
                "icon": "mdi:home-lightning-bolt",
                "factor": current.get("operation_mode_factor"),
                "since": current.get("execution_time"),
                "next_mode": str(upcoming.get("operation_mode_id") or "").lower() or None,
                "next_change": upcoming.get("execution_time"),
                "plan_id": (plan or {}).get("id"),
            },
        )
    return len(states)


def record_run(store: Any, error: str | None) -> None:
    data = store.load()
    data["last_run"] = {"ok": error is None, "at": datetime.now(timezone.utc).isoformat()}
    if error is not None:
        data["last_run"]["error"] = error
    store.save(data)


async def run_forever(ha: HaApi, eos: EosApi, store: Any, runtime: Runtime, interval: int) -> None:
    """Background loop. Errors are logged and retried on the next round.

    A round starts every `interval` seconds, or at once when someone asks for
    a new plan (runtime.wake).
    """
    while True:
        runtime.wake.clear()
        try:
            data = store.load()
            await hold_eos_timer(eos)
            if data["finished"]:
                await plan_once(ha, eos, store, runtime)
                record_run(store, None)
        except (EosError, HaError) as err:
            log.warning("bridge round failed: %s", err)
            if store.load()["finished"]:
                record_run(store, str(err))
        except Exception:  # keep the loop alive
            log.exception("bridge round crashed")
        try:
            await asyncio.wait_for(runtime.wake.wait(), interval)
        except asyncio.TimeoutError:
            pass
