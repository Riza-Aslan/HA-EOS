from datetime import datetime, timezone

from ha_eos import bridge, entities, eos_config as c, units, wizard
from tests import fake_ha

NOW = datetime(2026, 12, 11, 9, 30, tzinfo=timezone.utc)
CAR = {"capacity_kwh": 50.0, "max_charge_w": 11000, "target_soc": 80, "ready_by": "07:00",
       "ev_soc_entity": "sensor.auto_soc", "ev_plugged_entity": "binary_sensor.auto_angesteckt"}
WITH_CAR = {"plant": {"has_pv": False, "has_battery": False, "has_ev": True}, "ev": CAR}


def test_step_only_with_car():
    ids = lambda answers: [s["id"] for s in wizard.progress(  # noqa: E731
        {"answers": answers, "done": [], "skipped": []})]
    assert "ev" not in ids({})
    assert ids(WITH_CAR) == ["location", "plant", "ev", "price", "load", "meters"]


def test_deadline_is_the_next_time_the_clock_shows_it():
    assert c.next_deadline("07:00", NOW) == "2026-12-12T07:00:00+00:00"
    assert c.next_deadline("18:15", NOW) == "2026-12-11T18:15:00+00:00"
    assert c.next_deadline("09:30", NOW) == "2026-12-12T09:30:00+00:00"


def test_car_becomes_an_eos_vehicle():
    (path, value), = c.ev_writes(WITH_CAR, NOW)
    car = value["ev1"]
    assert path == "devices/electric_vehicles"
    assert car["profile_adjustment"] == {"nominal_capacity_wh": 50000, "max_charge_power_w": 11000}
    assert (car["min_soc_percentage"], car["max_soc_percentage"]) == (80, 100)
    assert car["min_soc_deadline_datetime"] == "2026-12-12T07:00:00+00:00"


def test_unticking_the_car_removes_it():
    answers = {**WITH_CAR, "plant": {"has_ev": False}}
    assert c.ev_writes(answers, NOW) == [("devices/electric_vehicles", {})]
    assert c.ev_writes({"plant": {"has_ev": True}}, NOW) == []  # ticked, step still open


def test_validation():
    clean, errors = wizard.validate("ev", {**CAR, "ready_by": "7:5", "ev_plugged_entity": ""}, WITH_CAR)
    assert errors == {} and clean["ready_by"] == "07:05" and not clean.get("ev_plugged_entity")
    _, errors = wizard.validate("ev", {**CAR, "ready_by": "25:00", "ev_soc_entity": ""}, WITH_CAR)
    assert errors == {"ready_by": "time", "ev_soc_entity": "required"}


def test_plug_sensor_is_offered_and_read():
    rows = entities.candidates("ev_plugged_entity", list(fake_ha.STATES.values()), {}, {})
    assert [r["entity_id"] for r in rows] == ["binary_sensor.auto_angesteckt"]
    assert rows[0]["check"]["code"] == "plug_on"
    assert units.plugged({"state": "off"}) is False
    assert units.check("plug", {"state": "5"})["code"] == "plug_state"


def test_car_soc_is_sent_to_eos():
    assert ("sensor.auto_soc", "soc", "ev1-soc-factor") in bridge.measurement_sources(WITH_CAR)
    assert bridge.measurement_sources({**WITH_CAR, "plant": {"has_ev": False}}) == []
