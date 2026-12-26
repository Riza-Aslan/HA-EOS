"""Build the entity lists the wizard offers for a field."""

from __future__ import annotations

from typing import Any

from . import units

# wizard field -> (kind of value, key in the energy dashboard suggestions)
FIELD_KINDS: dict[str, tuple[str, str | None]] = {
    "soc_entity": ("soc", None),
    "ev_soc_entity": ("soc", None),
    "ev_plugged_entity": ("plug", None),
    "action_normal": ("action", None),
    "action_hold": ("action", None),
    "action_charge": ("action", None),
    "load_meter_entities": ("energy", None),
    "grid_import_entities": ("energy", "grid_import"),
    "grid_export_entities": ("energy", "grid_export"),
    "pv_production_entities": ("energy", "pv_production"),
}
SOC_DOMAINS = {"sensor", "number", "input_number"}
# Things Home Assistant can "run": pressed or switched on when the action is due.
ACTION_DOMAINS = {"script", "scene", "button", "input_button", "switch", "input_boolean",
                  "automation"}


def is_candidate(kind: str, entity: dict[str, Any]) -> bool:
    """Cheap pre-filter: could this entity fit the field at all?"""
    entity_id = entity.get("entity_id", "")
    domain = entity_id.split(".", 1)[0]
    attrs = entity.get("attributes") or {}
    unit = str(attrs.get("unit_of_measurement") or "").lower()
    if kind == "action":
        return domain in ACTION_DOMAINS
    if kind == "plug":
        return domain == "input_boolean" or (
            domain == "binary_sensor"
            and attrs.get("device_class") in (None, "plug", "connectivity", "battery_charging")
        )
    if kind == "soc":
        # "%" alone also matches humidity, valve positions and the like, so a
        # percent value only counts when no other device class claims it.
        device_class = attrs.get("device_class")
        return domain in SOC_DOMAINS and (
            device_class == "battery" or (unit == "%" and not device_class)
        )
    return domain == "sensor" and (
        attrs.get("device_class") == "energy" or unit in units.ENERGY_FACTORS
    )


def describe(
    kind: str, entity: dict[str, Any], registry: dict[str, Any], suggested: bool = False
) -> dict[str, Any]:
    entity_id = entity["entity_id"]
    attrs = entity.get("attributes") or {}
    entry = (registry.get("entities") or {}).get(entity_id) or {}
    device = (registry.get("devices") or {}).get(entry.get("device_id") or "") or {}
    area = (registry.get("areas") or {}).get(entry.get("area_id") or device.get("area_id") or "")
    return {
        "entity_id": entity_id,
        "name": attrs.get("friendly_name") or entity_id,
        "device": device.get("name_by_user") or device.get("name") or "",
        "area": (area or {}).get("name") or "",
        "state": entity.get("state"),
        "unit": attrs.get("unit_of_measurement") or "",
        "suggested": suggested,
        "check": units.check(kind, entity),
    }


def candidates(
    field: str,
    states: list[dict[str, Any]],
    registry: dict[str, Any],
    suggestions: dict[str, list[str]],
    query: str = "",
    show_all: bool = False,
    limit: int = 60,
) -> list[dict[str, Any]]:
    """Entities for a field: dashboard suggestions first, then working ones."""
    kind, suggestion_key = FIELD_KINDS[field]
    suggested = set(suggestions.get(suggestion_key or "", []))
    registry_entities = registry.get("entities") or {}
    words = query.lower().split()

    rows = []
    for entity in states:
        entity_id = entity.get("entity_id", "")
        entry = registry_entities.get(entity_id) or {}
        if entry.get("disabled_by") or entry.get("hidden_by"):
            continue
        if not show_all and entity_id not in suggested and not is_candidate(kind, entity):
            continue
        row = describe(kind, entity, registry, entity_id in suggested)
        haystack = " ".join((row["entity_id"], row["name"], row["device"], row["area"])).lower()
        if all(word in haystack for word in words):
            rows.append(row)

    order = {"ok": 0, "warn": 1, "error": 2}
    rows.sort(key=lambda r: (not r["suggested"], order[r["check"]["level"]], r["name"].lower()))
    return rows[:limit]
