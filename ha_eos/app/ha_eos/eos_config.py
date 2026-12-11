"""Map the wizard answers to EOS configuration writes.

Pure functions. Idea and defaults follow dr-apple/eos-ha
(custom_components/eos_ha/eos_config.py, MIT License, Copyright (c) 2026 dr-apple);
paths and value shapes were rewritten for and checked against EOS 0.4.0rc6
(PUT /v1/config/<path>) on a running server.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

Write = tuple[str, Any]

BATTERY_ID = "battery1"
INVERTER_ID = "inverter1"
SOC_KEY = f"{BATTERY_ID}-soc-factor"
EV_ID = "ev1"
EV_SOC_KEY = f"{EV_ID}-soc-factor"
EV_DEADLINE_PATH = f"devices/electric_vehicles/{EV_ID}/min_soc_deadline_datetime"

# EOS refuses to plan without a PV forecast. A plane with 0 kWp gives it a
# forecast of zero, which is exactly what "no PV" means.
NO_PV_PLANE = {
    "peakpower": 0.0,
    "surface_tilt": 30.0,
    "surface_azimuth": 180.0,
    "inverter_paco": 1000,
}
FALLBACK_INVERTER_W = 1000

METER_FIELDS = {
    # wizard step, wizard field, EOS setting
    "load": ("load", "load_meter_entities", "measurement/load_emr_keys"),
    "grid_import": ("meters", "grid_import_entities", "measurement/grid_import_emr_keys"),
    "grid_export": ("meters", "grid_export_entities", "measurement/grid_export_emr_keys"),
    "pv_production": ("meters", "pv_production_entities", "measurement/pv_production_emr_keys"),
}


def _windows(value: float) -> dict[str, Any]:
    """One value for the whole day, in the window format EOS expects."""
    return {"windows": [{"start_time": "00:00", "duration": "24 hours", "value": value}]}


def meter_key(entity_id: str) -> str:
    """EOS measurement key for a Home Assistant meter entity."""
    return "ha_" + re.sub(r"[^a-z0-9]+", "_", entity_id.lower()).strip("_")


def has(answers: dict[str, Any], what: str) -> bool:
    """Plant flag from the 'plant' step: has_pv, has_battery or has_ev."""
    return bool((answers.get("plant") or {}).get(what))


def location_writes(answers: dict[str, Any]) -> list[Write]:
    loc = answers["location"]
    return [
        ("general/latitude", float(loc["latitude"])),
        ("general/longitude", float(loc["longitude"])),
    ]


def price_writes(answers: dict[str, Any]) -> list[Write]:
    price = answers["price"]
    writes: list[Write]
    if price["source"] == "energycharts":
        writes = [
            ("elecprice/provider", "ElecPriceEnergyCharts"),
            ("elecprice/energycharts/bidding_zone", price.get("bidding_zone") or "DE-LU"),
            # gross = (spot price + fee) * (100 + percent) / 100
            ("elecfee/provider", "ElecFeeFixed"),
            (
                "elecfee/elecfeefixed/consumption_amt_kwh",
                _windows(float(price.get("fee_per_kwh") or 0)),
            ),
            (
                "elecfee/elecfeefixed/consumption_percent_amt",
                _windows(float(price.get("vat_percent") or 0)),
            ),
        ]
    else:
        writes = [
            ("elecprice/provider", "ElecPriceFixed"),
            (
                "elecprice/elecpricefixed/elecprice_marketprice_amt_kwh",
                _windows(float(price["fixed_price"])),
            ),
            ("elecfee/provider", None),  # the contract price already contains everything
        ]
    writes += [
        ("feedintariff/provider", "FeedInTariffFixed"),
        (
            "feedintariff/feedintarifffixed/feed_in_tariff_amt_kwh",
            _windows(float(price["feed_in"])),
        ),
    ]
    return writes


def _planes(answers: dict[str, Any]) -> list[dict[str, Any]]:
    if not has(answers, "has_pv"):
        return []
    return (answers.get("pv") or {}).get("planes") or []


def plane_list(planes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert wizard PV planes to EOS plane settings."""
    result = []
    for plane in planes:
        item: dict[str, Any] = {
            "peakpower": float(plane["peakpower"]),
            "surface_tilt": float(plane["tilt"]),
            "surface_azimuth": float(plane["azimuth"]),
            "inverter_paco": int(plane["inverter_paco"]),
        }
        if plane.get("name"):
            item["name"] = str(plane["name"])
        result.append(item)
    return result


def pv_writes(answers: dict[str, Any]) -> list[Write]:
    planes = plane_list(_planes(answers)) or [dict(NO_PV_PLANE)]
    return [
        ("pvforecast/provider", "PVForecastAkkudoktor"),
        # "local" computes the forecast inside EOS from weather data. The remote
        # Akkudoktor API answered HTTP 400 for south-facing planes (azimuth 180)
        # when this was written.
        ("pvforecast/akkudoktor/backend", "local"),
        ("pvforecast/planes", planes),
    ]


def device_writes(answers: dict[str, Any]) -> list[Write]:
    """Battery and inverter. Needs the battery answers when a battery exists."""
    battery = (answers.get("battery") or {}) if has(answers, "has_battery") else {}
    planes = _planes(answers)

    if planes:
        inverter_w = sum(int(p["inverter_paco"]) for p in planes)
    elif battery:
        inverter_w = int(battery["max_discharge_w"])
    else:
        inverter_w = FALLBACK_INVERTER_W

    adjustment: dict[str, Any] = {"nominal_power_w": inverter_w}
    inverter: dict[str, Any] = {
        "device_id": INVERTER_ID,
        "inverter_profile": "generic-hybrid",
        "profile_adjustment": adjustment,
    }
    inverters: Write = ("devices/inverters", {INVERTER_ID: inverter})

    if not battery:
        # Detach the battery from the inverter before removing it.
        return [inverters, ("devices/batteries", {})]

    adjustment["max_ac_charge_power_w"] = int(battery["ac_charge_w"])
    inverter["battery_id"] = BATTERY_ID
    batteries = {
        BATTERY_ID: {
            "device_id": BATTERY_ID,
            "battery_profile": "generic-lfp",
            "profile_adjustment": {
                "nominal_capacity_wh": int(round(float(battery["capacity_kwh"]) * 1000)),
                "max_charge_power_w": int(battery["max_charge_w"]),
                "max_discharge_power_w": int(battery["max_discharge_w"]),
            },
            "min_soc_percentage": int(battery["min_soc"]),
            "max_soc_percentage": int(battery["max_soc"]),
        }
    }
    return [("devices/batteries", batteries), inverters]


def ev_answers(answers: dict[str, Any]) -> dict[str, Any]:
    """The car's answers, empty when there is no car or the step is still open."""
    return (answers.get("ev") or {}) if has(answers, "has_ev") else {}


def next_deadline(ready_by: str, now: datetime) -> str:
    """The next time the clock shows 'ready_by' (HH:MM), as ISO timestamp.

    EOS wants one fixed moment by which the car is charged; people think in
    "every morning at seven". The bridge moves the moment on once it has passed.
    """
    hour, minute = (int(part) for part in ready_by.split(":")[:2])
    when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if when <= now:
        when += timedelta(days=1)
    return when.isoformat()


def ev_writes(answers: dict[str, Any], now: datetime) -> list[Write]:
    """The electric car. For EOS a car is a battery with a charge target and a deadline."""
    if not has(answers, "has_ev"):
        return [("devices/electric_vehicles", {})]
    car = ev_answers(answers)
    if not car:
        return []  # step not filled in yet
    return [("devices/electric_vehicles", {
        EV_ID: {
            "device_id": EV_ID,
            "battery_profile": "generic-lfp",
            "profile_adjustment": {
                "nominal_capacity_wh": int(round(float(car["capacity_kwh"]) * 1000)),
                "max_charge_power_w": int(car["max_charge_w"]),
            },
            # For a vehicle the lower limit is the charge target at the deadline.
            "min_soc_percentage": int(car["target_soc"]),
            "max_soc_percentage": 100,
            "min_soc_deadline_datetime": next_deadline(car["ready_by"], now),
        }
    })]


def _meter_keys(answers: dict[str, Any], name: str) -> list[str]:
    step, field, _ = METER_FIELDS[name]
    return [meter_key(e) for e in (answers.get(step) or {}).get(field) or []]


def load_writes(answers: dict[str, Any]) -> list[Write]:
    load = answers.get("load") or {}
    keys = _meter_keys(answers, "load")
    return [
        ("load/loadakkudoktor/loadakkudoktor_year_energy_kwh", float(load["annual_kwh"])),
        (METER_FIELDS["load"][2], keys),
        # The adjusted provider corrects the standard profile with the real meter.
        ("load/provider", "LoadAkkudoktorAdjusted" if keys else "LoadAkkudoktor"),
    ]


def meter_writes(answers: dict[str, Any]) -> list[Write]:
    return [
        (METER_FIELDS[name][2], _meter_keys(answers, name))
        for name in ("grid_import", "grid_export", "pv_production")
    ]


def writes_for_step(
    step_id: str, answers: dict[str, Any], now: datetime | None = None
) -> list[Write]:
    """The EOS writes that follow from saving one wizard step."""
    now = now or datetime.now().astimezone()
    battery_known = bool(answers.get("battery")) or not has(answers, "has_battery")
    pv_known = bool((answers.get("pv") or {}).get("planes")) or not has(answers, "has_pv")

    if step_id == "location":
        return location_writes(answers)
    if step_id == "price":
        return price_writes(answers)
    if step_id == "plant":
        writes: list[Write] = []
        if pv_known:
            writes += pv_writes(answers)
        if pv_known and battery_known:
            writes += device_writes(answers)
        return writes + ev_writes(answers, now)
    if step_id == "ev":
        return ev_writes(answers, now)
    if step_id == "pv":
        return pv_writes(answers) + (device_writes(answers) if battery_known else [])
    if step_id == "battery":
        return device_writes(answers) if pv_known else []
    if step_id == "load":
        return load_writes(answers)
    if step_id == "meters":
        return meter_writes(answers)
    return []
