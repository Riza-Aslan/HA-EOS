from datetime import datetime, timedelta, timezone

from ha_eos import units


def ent(state, unit="", **attrs):
    return {"entity_id": "sensor.x", "state": state,
            "attributes": {"unit_of_measurement": unit, **attrs},
            "last_updated": datetime.now(timezone.utc).isoformat()}


def test_soc_percent_becomes_factor():
    assert units.soc_factor(ent("41", "%")) == 0.41
    assert units.soc_factor(ent("100", "%")) == 1.0
    assert units.soc_factor(ent("1", "%")) == 0.01  # 1 % is not "full"


def test_soc_factor_without_unit_is_kept():
    assert units.soc_factor(ent("0.41")) == 0.41
    assert units.soc_factor(ent("41")) == 0.41


def test_soc_rejects_garbage():
    for state in ("unavailable", "unknown", "", "abc", "140", "-3", "nan", "inf"):
        assert units.soc_factor(ent(state, "%")) is None, state


def test_energy_units():
    assert units.energy_kwh(ent("4567000", "Wh")) == 4567.0
    assert units.energy_kwh(ent("8123.4", "kWh")) == 8123.4
    assert units.energy_kwh(ent("12.5", "MWh")) == 12500.0
    assert units.energy_kwh(ent("512", "W")) is None
    assert units.energy_kwh(ent("unavailable", "kWh")) is None
    assert units.energy_kwh(ent("-1", "kWh")) is None


def test_decimal_comma():
    assert units.to_float("3,5") == 3.5


def test_check_codes():
    total = {"state_class": "total_increasing"}
    assert units.check("soc", None)["code"] == "missing"
    assert units.check("soc", ent("unavailable", "%"))["code"] == "unavailable"
    assert units.check("soc", ent("on"))["code"] == "not_numeric"
    assert units.check("soc", ent("41", "%"))["level"] == "ok"
    assert units.check("soc", ent("41"))["code"] == "soc_no_unit"
    assert units.check("soc", ent("140", "%"))["code"] == "soc_range"
    assert units.check("energy", ent("512", "W"))["code"] == "energy_is_power"
    assert units.check("energy", ent("5", "m³"))["code"] == "energy_unit"
    assert units.check("energy", ent("5", "kWh"))["code"] == "energy_not_total"
    assert units.check("energy", ent("5", "kWh", **total))["code"] == "energy_ok"


def test_stale_meter_warns():
    old = ent("5", "kWh", state_class="total_increasing")
    old["last_updated"] = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()
    result = units.check("energy", old)
    assert result["code"] == "stale" and result["level"] == "warn"
