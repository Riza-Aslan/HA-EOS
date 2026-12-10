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

log = logging.getLogger("ha_eos.bridge")


def measurement_sources(answers: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(entity_id, kind, EOS measurement key) for everything the user picked."""
    sources: list[tuple[str, str, str]] = []
    if eos_config.has(answers, "has_battery"):
        soc_entity = (answers.get("battery") or {}).get("soc_entity")
        if soc_entity:
            sources.append((soc_entity, "soc", eos_config.SOC_KEY))
    for step, field, _ in eos_config.METER_FIELDS.values():
        for entity_id in (answers.get(step) or {}).get(field) or []:
            sources.append((entity_id, "energy", eos_config.meter_key(entity_id)))
    return sources


async def push_measurements(ha: HaApi, eos: EosApi, answers: dict[str, Any]) -> list[dict[str, Any]]:
    """Send the current values to EOS. Returns one report line per source."""
    report = []
    now = datetime.now(timezone.utc).isoformat()
    for entity_id, kind, key in measurement_sources(answers):
        entity = await ha.state(entity_id)
        value = units.convert(kind, entity) if entity else None
        line = {"entity_id": entity_id, "key": key, "value": value, "sent": False}
        # Unusable states are skipped, so EOS never sees "unavailable".
        if value is not None:
            try:
                await eos.put_measurement(key, value, now)
                line["sent"] = True
            except EosError as err:
                line["error"] = str(err)
        report.append(line)
    return report


async def publish_plan(ha: HaApi, eos: EosApi) -> int:
    """Write one sensor per controlled device with what EOS wants right now."""
    plan = await eos.plan()
    states = parse.actuator_states(plan, datetime.now(timezone.utc))
    for actuator, slot in states.items():
        current, upcoming = slot["current"] or {}, slot["next"] or {}
        slug = "".join(c if c.isalnum() else "_" for c in actuator.lower())
        await ha.set_state(
            f"sensor.ha_eos_{slug}_mode",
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


async def run_forever(ha: HaApi, eos: EosApi, store: Any, interval: int) -> None:
    """Background loop. Errors are logged and retried on the next round."""
    while True:
        try:
            answers = store.load()["answers"]
            if ha.configured and answers:
                await push_measurements(ha, eos, answers)
                await publish_plan(ha, eos)
        except (EosError, HaError) as err:
            log.warning("bridge round failed: %s", err)
        except Exception:  # keep the loop alive
            log.exception("bridge round crashed")
        await asyncio.sleep(interval)
