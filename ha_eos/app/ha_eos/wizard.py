"""The setup assistant: steps, fields and validation. Texts live in translations/."""

from __future__ import annotations

from typing import Any

from . import eos_config, units

BIDDING_ZONES = [
    "DE-LU", "AT", "BE", "CH", "CZ", "DK1", "DK2", "FR", "HU", "IT-NORTH", "NL", "NO2",
    "PL", "SE4", "SI",
]

PLANE_FIELDS = [
    {"key": "name", "type": "text", "required": False, "max_len": 40},
    {"key": "peakpower", "type": "number", "min": 0.05, "max": 500, "default": 5.0, "unit": "kWp"},
    {"key": "azimuth", "type": "azimuth", "min": 0, "max": 360, "default": 180, "unit": "°"},
    {"key": "tilt", "type": "number", "min": 0, "max": 90, "default": 30, "unit": "°"},
    {"key": "inverter_paco", "type": "number", "min": 50, "max": 500000, "default": 5000,
     "unit": "W", "integer": True},
]

STEPS: list[dict[str, Any]] = [
    {"id": "location", "fields": [
        {"key": "latitude", "type": "number", "min": -90, "max": 90, "unit": "°"},
        {"key": "longitude", "type": "number", "min": -180, "max": 180, "unit": "°"},
    ]},
    {"id": "plant", "fields": [
        {"key": "has_pv", "type": "bool", "default": True},
        {"key": "has_battery", "type": "bool", "default": True},
        {"key": "has_ev", "type": "bool", "default": False},
    ]},
    {"id": "pv", "needs": "has_pv", "fields": [
        {"key": "planes", "type": "planes", "fields": PLANE_FIELDS},
    ]},
    {"id": "battery", "needs": "has_battery", "fields": [
        {"key": "capacity_kwh", "type": "number", "min": 0.2, "max": 1000, "default": 10.0,
         "unit": "kWh"},
        {"key": "max_charge_w", "type": "number", "min": 50, "max": 500000, "default": 5000,
         "unit": "W", "integer": True},
        {"key": "max_discharge_w", "type": "number", "min": 50, "max": 500000, "default": 5000,
         "unit": "W", "integer": True},
        {"key": "ac_charge_w", "type": "number", "min": 0, "max": 500000, "default": 3000,
         "unit": "W", "integer": True},
        {"key": "min_soc", "type": "number", "min": 0, "max": 95, "default": 10, "unit": "%",
         "integer": True},
        {"key": "max_soc", "type": "number", "min": 5, "max": 100, "default": 100, "unit": "%",
         "integer": True},
        {"key": "soc_entity", "type": "entity", "required": True},
    ]},
    {"id": "ev", "needs": "has_ev", "fields": [
        {"key": "capacity_kwh", "type": "number", "min": 1, "max": 300, "default": 50.0,
         "unit": "kWh"},
        {"key": "max_charge_w", "type": "number", "min": 1000, "max": 50000, "default": 11000,
         "unit": "W", "integer": True},
        {"key": "target_soc", "type": "number", "min": 10, "max": 100, "default": 80, "unit": "%",
         "integer": True},
        {"key": "ready_by", "type": "time", "default": "07:00"},
        {"key": "ev_soc_entity", "type": "entity", "required": True},
        {"key": "ev_plugged_entity", "type": "entity", "required": False},
    ]},
    {"id": "price", "fields": [
        {"key": "source", "type": "select", "options": ["energycharts", "fixed"],
         "default": "fixed"},
        {"key": "bidding_zone", "type": "select", "options": BIDDING_ZONES, "default": "DE-LU",
         "plain_options": True, "show_if": {"source": "energycharts"}},
        {"key": "fee_per_kwh", "type": "number", "min": 0, "max": 2, "default": 0.15,
         "unit": "/kWh", "currency": True, "show_if": {"source": "energycharts"}},
        {"key": "vat_percent", "type": "number", "min": 0, "max": 50, "default": 19, "unit": "%",
         "show_if": {"source": "energycharts"}},
        {"key": "fixed_price", "type": "number", "min": 0, "max": 5, "default": 0.30,
         "unit": "/kWh", "currency": True, "show_if": {"source": "fixed"}},
        {"key": "feed_in", "type": "number", "min": 0, "max": 5, "default": 0.08, "unit": "/kWh",
         "currency": True},
    ]},
    {"id": "load", "optional": True, "fields": [
        {"key": "annual_kwh", "type": "number", "min": 100, "max": 1000000, "default": 3500,
         "unit": "kWh"},
        {"key": "load_meter_entities", "type": "entities", "required": False},
    ]},
    {"id": "meters", "optional": True, "fields": [
        {"key": "grid_import_entities", "type": "entities", "required": False},
        {"key": "grid_export_entities", "type": "entities", "required": False},
        {"key": "pv_production_entities", "type": "entities", "required": False, "needs": "has_pv"},
    ]},
    # What should happen with the battery when the plan says so. Without this
    # step HA-EOS only shows the plan.
    {"id": "control", "needs": "has_battery", "optional": True, "fields": [
        {"key": "route", "type": "select", "options": ["evcc", "ha"], "default": "evcc"},
        {"key": "evcc_url", "type": "url", "max_len": 200, "show_if": {"route": "evcc"},
         "detect": "api/control/evcc/detect"},
        {"key": "action_normal", "type": "entity", "show_if": {"route": "ha"}},
        {"key": "action_hold", "type": "entity", "show_if": {"route": "ha"}},
        {"key": "action_charge", "type": "entity", "required": False, "show_if": {"route": "ha"}},
        {"key": "stage", "type": "select", "options": ["off", "dry_run", "active"],
         "default": "dry_run"},
    ]},
]
STEP_IDS = [s["id"] for s in STEPS]


def step(step_id: str) -> dict[str, Any]:
    return next(s for s in STEPS if s["id"] == step_id)


def visible(item: dict[str, Any], answers: dict[str, Any]) -> bool:
    """Steps and fields with 'needs' only appear when the plant has that part."""
    need = item.get("needs")
    return not need or eos_config.has(answers, need)


def _number(spec: dict[str, Any], raw: Any) -> tuple[Any, str | None]:
    value = units.to_float(raw)
    if value is None:
        return None, "number"
    if value < spec["min"] or value > spec["max"]:
        return None, "range"
    return (int(round(value)) if spec.get("integer") else value), None


def _field(spec: dict[str, Any], raw: Any, values: dict[str, Any]) -> tuple[Any, Any]:
    """Validate one field. Returns (clean value, error) where error is a code or dict."""
    kind = spec["type"]
    empty = raw is None or raw == "" or raw == []
    required = spec.get("required", True)

    for other, wanted in (spec.get("show_if") or {}).items():
        if values.get(other) != wanted:
            return (raw if not empty else spec.get("default")), None  # hidden: keep, don't judge

    if kind == "bool":
        return bool(raw), None
    if empty:
        if kind == "entities":
            return [], None
        return (None, "required") if required else (None, None)
    if kind in ("number", "azimuth"):
        return _number(spec, raw)
    if kind == "time":
        parts = str(raw).split(":")
        if (len(parts) < 2 or not all(p.isdigit() for p in parts[:2])
                or int(parts[0]) > 23 or int(parts[1]) > 59):
            return None, "time"
        return f"{int(parts[0]):02d}:{int(parts[1]):02d}", None
    if kind == "text":
        return str(raw).strip()[: spec.get("max_len", 80)], None
    if kind == "url":
        url = str(raw).strip().rstrip("/")
        scheme, _, rest = url.partition("://")
        if (scheme not in ("http", "https") or not rest or len(url) > spec.get("max_len", 200)
                or any(c.isspace() or c in "\"'<>" for c in url)):
            return None, "url"
        return url, None
    if kind == "select":
        return (raw, None) if raw in spec["options"] else (None, "choice")
    if kind == "entity":
        return (raw, None) if _is_entity_id(raw) else (None, "entity")
    if kind == "entities":
        if not isinstance(raw, list) or not all(_is_entity_id(e) for e in raw):
            return None, "entity"
        return list(dict.fromkeys(raw)), None
    if kind == "planes":
        if not isinstance(raw, list):
            return None, "required"
        planes, errors, failed = [], [], False
        for item in raw:
            clean, problems = {}, {}
            for sub in spec["fields"]:
                clean[sub["key"]], problem = _field(sub, (item or {}).get(sub["key"]), {})
                if problem:
                    problems[sub["key"]] = problem
            planes.append(clean)
            errors.append(problems)
            failed = failed or bool(problems)
        return (None, errors) if failed else (planes, None)
    raise ValueError(f"unknown field type {kind}")


def _is_entity_id(value: Any) -> bool:
    if not isinstance(value, str) or value.count(".") != 1 or len(value) > 255:
        return False
    return all(c.isalnum() or c in "_." for c in value) and value == value.lower()


def validate(step_id: str, values: dict[str, Any], answers: dict[str, Any]) -> tuple[dict, dict]:
    """Check the values of one step. Returns (clean values, errors by field)."""
    clean: dict[str, Any] = {}
    errors: dict[str, Any] = {}
    for spec in step(step_id)["fields"]:
        if not visible(spec, answers):
            continue
        clean[spec["key"]], problem = _field(spec, values.get(spec["key"]), values)
        if problem:
            errors[spec["key"]] = problem
    if step_id == "battery" and not errors and clean["min_soc"] >= clean["max_soc"]:
        errors["max_soc"] = "soc_order"
    return clean, errors


def progress(state: dict[str, Any]) -> list[dict[str, Any]]:
    """Step list with status for the current answers."""
    answers = state["answers"]
    result = []
    for item in STEPS:
        if not visible(item, answers):
            continue
        step_id = item["id"]
        status = "done" if step_id in state["done"] else (
            "skipped" if step_id in state["skipped"] else "open")
        result.append({
            "id": step_id,
            "optional": bool(item.get("optional")),
            "status": status,
            "fields": [f for f in item["fields"] if visible(f, answers)],
        })
    return result


def missing_required(state: dict[str, Any]) -> list[str]:
    return [s["id"] for s in progress(state) if not s["optional"] and s["status"] != "done"]
