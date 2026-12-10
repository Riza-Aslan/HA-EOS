"""Pure helpers that turn EOS API payloads into simple structures.

Taken from dr-apple/eos-ha (custom_components/eos_ha/parse.py, MIT License,
Copyright (c) 2026 dr-apple), unchanged apart from this header.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any


def parse_time(value: str | None) -> datetime | None:
    """Parse an ISO timestamp from EOS (always carries a UTC offset)."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def actuator_states(plan: dict[str, Any] | None, now: datetime) -> dict[str, dict[str, Any]]:
    """Return per actuator the instruction that is active now and the next one.

    Result: {actuator_id: {"current": instruction | None, "next": instruction | None}}
    """
    result: dict[str, dict[str, Any]] = {}
    if not plan:
        return result

    for instruction in plan.get("instructions") or []:
        actuator = instruction.get("actuator_id") or instruction.get("resource_id")
        when = parse_time(instruction.get("execution_time"))
        if not actuator or when is None:
            continue

        slot = result.setdefault(actuator, {"current": None, "next": None})
        if when <= now:
            best = slot["current"]
            if best is None or when > parse_time(best["execution_time"]):
                slot["current"] = instruction
        else:
            best = slot["next"]
            if best is None or when < parse_time(best["execution_time"]):
                slot["next"] = instruction

    return result


def series_rows(solution: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Merge EOS prediction and solution tables into one row per interval.

    Values keep their EOS units: energy in Wh per interval, prices per kWh.
    """
    if not solution:
        return []

    solved = (solution.get("solution") or {}).get("data") or {}
    predicted = (solution.get("prediction") or {}).get("data") or {}

    rows: list[dict[str, Any]] = []
    for time in sorted(set(solved) | set(predicted)):
        sol = solved.get(time) or {}
        pred = predicted.get(time) or {}

        soc_factor = next(
            (
                value
                for key, value in sol.items()
                if key.endswith("_soc_factor") and isinstance(value, (int, float))
            ),
            None,
        )

        rows.append(
            {
                "time": time,
                "pv_wh": pred.get("pvforecast_ac_energy_wh"),
                "load_wh": sol.get("load_energy_wh", pred.get("loadforecast_energy_wh")),
                "grid_import_wh": sol.get("grid_consumption_energy_wh"),
                "grid_export_wh": sol.get("grid_feedin_energy_wh"),
                "price_kwh": pred.get("elec_price_amt_kwh"),
                "feed_in_kwh": pred.get("feed_in_tariff_amt_kwh"),
                "soc_percent": None if soc_factor is None else round(soc_factor * 100, 1),
                "costs_amt": sol.get("costs_amt"),
                "revenue_amt": sol.get("revenue_amt"),
            }
        )
    return rows
