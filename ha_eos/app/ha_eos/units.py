"""Unit conversion and plausibility checks for Home Assistant entity states.

Pure functions. EOS wants the state of charge as a factor 0..1 and meter
readings in kWh; Home Assistant delivers percent, Wh, kWh or MWh.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

ENERGY_FACTORS = {"wh": 0.001, "kwh": 1.0, "mwh": 1000.0}
POWER_UNITS = {"w", "kw", "mw", "va", "kva"}
UNAVAILABLE = {"unavailable", "unknown", "none", ""}
STALE_HOURS = 24
PLUG_ON = {"on", "true", "1", "connected", "plugged", "plugged_in", "charging"}
PLUG_OFF = {"off", "false", "0", "disconnected", "unplugged", "not_connected"}


def to_float(state: Any) -> float | None:
    if state is None or str(state).strip().lower() in UNAVAILABLE:
        return None
    try:
        value = float(str(state).replace(",", "."))
    except ValueError:
        return None
    return value if value == value and abs(value) != float("inf") else None


def _unit(entity: dict[str, Any]) -> str:
    return str((entity.get("attributes") or {}).get("unit_of_measurement") or "").strip()


def soc_factor(entity: dict[str, Any]) -> float | None:
    """State of charge as factor 0..1, or None if the state is not usable."""
    value = to_float(entity.get("state"))
    if value is None:
        return None
    if _unit(entity) != "%" and 0 <= value <= 1:
        return value  # already a factor
    if 0 <= value <= 100:
        return round(value / 100.0, 4)
    return None


def energy_kwh(entity: dict[str, Any]) -> float | None:
    """Meter reading in kWh, or None if state or unit is not usable."""
    value = to_float(entity.get("state"))
    factor = ENERGY_FACTORS.get(_unit(entity).lower())
    if value is None or factor is None or value < 0:
        return None
    return round(value * factor, 6)


def plugged(entity: dict[str, Any]) -> bool | None:
    """Is the car plugged in? None when the state does not say."""
    state = str(entity.get("state")).strip().lower()
    return True if state in PLUG_ON else False if state in PLUG_OFF else None


def convert(kind: str, entity: dict[str, Any]) -> float | None:
    return soc_factor(entity) if kind == "soc" else energy_kwh(entity)


def age_hours(entity: dict[str, Any], now: datetime | None = None) -> float | None:
    stamp = entity.get("last_reported") or entity.get("last_updated")
    if not stamp:
        return None
    try:
        when = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return ((now or datetime.now(timezone.utc)) - when).total_seconds() / 3600


def check(kind: str, entity: dict[str, Any] | None) -> dict[str, Any]:
    """Judge an entity for a field. Returns level (ok/warn/error), code and params.

    The code is a text key (see wizard.CHECK_TEXTS); params fill its placeholders.
    """
    if entity is None:
        return {"level": "error", "code": "missing", "params": {}}

    attrs = entity.get("attributes") or {}
    unit = _unit(entity)
    raw = str(entity.get("state"))
    params: dict[str, Any] = {"state": raw, "unit": unit}

    if kind == "action":
        # Scenes and buttons report "unknown" until first used; that is fine.
        gone = raw.strip().lower() == "unavailable"
        return {"level": "error" if gone else "ok",
                "code": "unavailable" if gone else "action_ok", "params": params}
    if raw.strip().lower() in UNAVAILABLE:
        return {"level": "error", "code": "unavailable", "params": params}
    if kind == "plug":
        answer = plugged(entity)
        if answer is None:
            return {"level": "error", "code": "plug_state", "params": params}
        return {"level": "ok", "code": "plug_on" if answer else "plug_off", "params": params}
    if to_float(raw) is None:
        return {"level": "error", "code": "not_numeric", "params": params}

    if kind == "soc":
        factor = soc_factor(entity)
        if factor is None:
            return {"level": "error", "code": "soc_range", "params": params}
        params["factor"] = factor
        params["percent"] = round(factor * 100, 1)
        if unit == "%":
            code, level = "soc_ok", "ok"
        elif to_float(raw) <= 1:  # type: ignore[operator]
            code, level = "soc_factor", "ok"
        else:
            code, level = "soc_no_unit", "warn"
    else:
        if unit.lower() in POWER_UNITS:
            return {"level": "error", "code": "energy_is_power", "params": params}
        kwh = energy_kwh(entity)
        if kwh is None:
            return {"level": "error", "code": "energy_unit", "params": params}
        params["kwh"] = round(kwh, 2)
        if attrs.get("state_class") not in ("total", "total_increasing"):
            code, level = "energy_not_total", "warn"
        else:
            code, level = "energy_ok", "ok"

    age = age_hours(entity)
    if level == "ok" and kind != "soc" and age is not None and age > STALE_HOURS:
        params["hours"] = round(age)
        code, level = "stale", "warn"
    return {"level": level, "code": code, "params": params}
