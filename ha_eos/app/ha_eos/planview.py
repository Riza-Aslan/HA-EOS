"""The plan in the shape the assistant and the integration show it."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from . import eos_config, parse


def device_kind(device_id: str) -> str:
    if device_id == eos_config.BATTERY_ID:
        return "battery"
    if device_id == eos_config.EV_ID:
        return "ev"
    return "other"


def devices(plan: dict[str, Any] | None, now: datetime) -> list[dict[str, Any]]:
    """Per controlled device: what EOS wants now and what comes next."""
    result = []
    for device_id, slot in parse.actuator_states(plan, now).items():
        current, upcoming = slot["current"] or {}, slot["next"] or {}
        result.append({
            "id": device_id,
            "kind": device_kind(device_id),
            "mode": str(current.get("operation_mode_id") or "").lower() or None,
            "factor": current.get("operation_mode_factor"),
            "since": current.get("execution_time"),
            "next_mode": str(upcoming.get("operation_mode_id") or "").lower() or None,
            "next_change": upcoming.get("execution_time"),
        })
    return result


def totals(rows: list[dict[str, Any]]) -> dict[str, float]:
    """Sums over the whole planning horizon."""
    total = lambda key: sum(r[key] or 0 for r in rows)  # noqa: E731
    return {
        "pv_kwh": round(total("pv_wh") / 1000, 1),
        "load_kwh": round(total("load_wh") / 1000, 1),
        "grid_import_kwh": round(total("grid_import_wh") / 1000, 1),
        "grid_export_kwh": round(total("grid_export_wh") / 1000, 1),
        "costs": round(total("costs_amt"), 2),
        "revenue": round(total("revenue_amt"), 2),
    }


def summary(plan: dict[str, Any] | None, solution: dict[str, Any] | None,
            now: datetime) -> dict[str, Any]:
    rows = parse.series_rows(solution)
    return {
        "rows": rows,
        "totals": totals(rows),
        "devices": devices(plan, now),
        "valid_until": (plan or {}).get("valid_until"),
    }
