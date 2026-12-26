from ha_eos import entities, wizard
from ha_eos.ha import energy_suggestions
from tests import fake_ha

PV_AND_BATTERY = {"plant": {"has_pv": True, "has_battery": True}}
GOOD_BATTERY = {"capacity_kwh": "10", "max_charge_w": 5000, "max_discharge_w": 5000,
                "ac_charge_w": 0, "min_soc": 10, "max_soc": 100, "soc_entity": "sensor.speicher_soc"}


def state(answers=None, done=(), skipped=()):
    return {"answers": answers or {}, "done": list(done), "skipped": list(skipped), "last_run": None}


def test_steps_follow_the_plant():
    ids = lambda answers: [s["id"] for s in wizard.progress(state(answers))]  # noqa: E731
    assert ids({}) == ["location", "plant", "price", "load", "meters"]
    assert ids(PV_AND_BATTERY) == ["location", "plant", "pv", "battery", "price", "load", "meters",
                                   "control"]  # only a battery can be controlled


def test_only_optional_steps_may_stay_open():
    done = ["location", "plant", "pv", "battery", "price"]
    assert wizard.missing_required(state(PV_AND_BATTERY, done)) == []
    assert wizard.missing_required(state(PV_AND_BATTERY, done[:-1])) == ["price"]


def test_battery_validation():
    clean, errors = wizard.validate("battery", GOOD_BATTERY, PV_AND_BATTERY)
    assert errors == {} and clean["capacity_kwh"] == 10.0 and clean["max_charge_w"] == 5000
    _, errors = wizard.validate("battery", {**GOOD_BATTERY, "soc_entity": ""}, PV_AND_BATTERY)
    assert errors == {"soc_entity": "required"}
    _, errors = wizard.validate("battery", {**GOOD_BATTERY, "min_soc": 80, "max_soc": 50}, PV_AND_BATTERY)
    assert errors == {"max_soc": "soc_order"}
    _, errors = wizard.validate("battery", {**GOOD_BATTERY, "capacity_kwh": "viel"}, PV_AND_BATTERY)
    assert errors == {"capacity_kwh": "number"}
    _, errors = wizard.validate("battery", {**GOOD_BATTERY, "soc_entity": "sensor.a b; DROP"}, PV_AND_BATTERY)
    assert errors == {"soc_entity": "entity"}


def test_hidden_price_fields_are_not_judged():
    clean, errors = wizard.validate(
        "price", {"source": "fixed", "fixed_price": 0.3, "feed_in": 0.08, "fee_per_kwh": ""}, {})
    assert errors == {} and clean["fixed_price"] == 0.3
    _, errors = wizard.validate("price", {"source": "energycharts", "bidding_zone": "XX",
                                          "fee_per_kwh": 0.1, "vat_percent": 19, "feed_in": 0}, {})
    assert errors == {"bidding_zone": "choice"}


def test_plane_errors_are_reported_per_plane():
    good = {"name": "", "peakpower": 5, "azimuth": 180, "tilt": 30, "inverter_paco": 5000}
    _, errors = wizard.validate("pv", {"planes": [good, {**good, "tilt": 120}]}, PV_AND_BATTERY)
    assert errors == {"planes": [{}, {"tilt": "range"}]}
    _, errors = wizard.validate("pv", {"planes": []}, PV_AND_BATTERY)
    assert errors == {"planes": "required"}


def test_pv_meter_hidden_without_pv():
    clean, _ = wizard.validate("meters", {"pv_production_entities": ["sensor.x"]}, {})
    assert "pv_production_entities" not in clean


def test_entity_candidates():
    states = list(fake_ha.STATES.values())
    registry = {"entities": {e["entity_id"]: e for e in fake_ha.WS["config/entity_registry/list"]},
                "devices": {d["id"]: d for d in fake_ha.WS["config/device_registry/list"]},
                "areas": {a["area_id"]: a for a in fake_ha.WS["config/area_registry/list"]}}
    suggestions = energy_suggestions(fake_ha.ENERGY)
    assert suggestions["grid_import"] == ["sensor.netzbezug_gesamt"]

    soc = entities.candidates("soc_entity", states, registry, suggestions)
    by_id = {e["entity_id"]: e for e in soc}
    assert [e["check"]["level"] for e in soc[:2]] == ["ok", "ok"]  # working ones first
    assert by_id["sensor.speicher_soc"]["device"] == "Wechselrichter"
    assert by_id["sensor.speicher_soc"]["area"] == "Keller"
    assert soc[-1]["check"]["code"] == "unavailable"
    assert "sensor.netz_leistung" not in [e["entity_id"] for e in soc]

    grid = entities.candidates("grid_import_entities", states, registry, suggestions)
    assert grid[0]["entity_id"] == "sensor.netzbezug_gesamt" and grid[0]["suggested"]
    assert "sensor.speicher_soc" not in [e["entity_id"] for e in grid]

    found = entities.candidates("grid_import_entities", states, registry, suggestions, query="einspeis")
    assert [e["entity_id"] for e in found] == ["sensor.einspeisung_gesamt"]

    everything = entities.candidates("grid_import_entities", states, registry, suggestions, show_all=True)
    power = next(e for e in everything if e["entity_id"] == "sensor.netz_leistung")
    assert power["check"]["code"] == "energy_is_power"
