"""The add-on as a whole, against stand-ins for EOS, Home Assistant and evcc."""

import time

import pytest
from fastapi.testclient import TestClient

from ha_eos.server import create_app
from tests import fake_eos, fake_evcc, fake_ha

STEPS = {
    "location": {"latitude": 52.52, "longitude": 13.405},
    "plant": {"has_pv": True, "has_battery": True, "has_ev": True},
    "pv": {"planes": [{"name": "", "peakpower": 5, "azimuth": 180, "tilt": 30,
                       "inverter_paco": 5000}]},
    "battery": {"capacity_kwh": 10, "max_charge_w": 5000, "max_discharge_w": 5000,
                "ac_charge_w": 3000, "min_soc": 10, "max_soc": 100,
                "soc_entity": "sensor.speicher_soc"},
    "ev": {"capacity_kwh": 50, "max_charge_w": 11000, "target_soc": 80, "ready_by": "07:00",
           "ev_soc_entity": "sensor.auto_soc", "ev_plugged_entity": "binary_sensor.auto_angesteckt"},
    "price": {"source": "fixed", "fixed_price": 0.3, "feed_in": 0.08},
}


@pytest.fixture
def client(make_settings):
    with TestClient(create_app(make_settings())) as client:
        yield client


def set_up(client, **extra):
    for step, values in {**STEPS, **extra}.items():
        answer = client.post(f"/api/step/{step}", json={"values": values})
        assert answer.status_code == 200, (step, answer.text)
    answer = client.post("/api/finish")
    assert answer.status_code == 200, answer.text
    return answer.json()


def token(client):
    assert client.post("/api/integration/install").json()["ok"]
    return {"Authorization": "Bearer " + client.app.state.runtime_token()}


def test_setup_to_plan(client):
    result = set_up(client)
    assert result["ok"] and {d["id"]: d["mode"] for d in result["devices"]} == {
        "battery1": "non_export", "ev1": "idle"}
    assert fake_eos.STATE["config"]["ems"]["mode"] == "DISABLED"  # HA-EOS starts the runs
    assert {m["key"] for m in fake_eos.STATE["measurements"]} == {
        "battery1-soc-factor", "ev1-soc-factor"}
    state = client.get("/api/state").json()
    assert state["finished"] and state["integration"]["step"] == "install"
    # without the integration the plan is written as plain states
    assert fake_ha.STATES["sensor.ha_eos_battery1_mode"]["state"] == "non_export"


def test_integration_interface_needs_the_token(client):
    set_up(client)
    assert client.get("/integration/state").status_code == 401
    assert client.get("/integration/state", headers={"Authorization": "Bearer x"}).status_code == 401
    headers = token(client)
    state = client.get("/integration/state", headers=headers).json()
    assert state["finished"] and state["eos"]["ok"] and state["currency"] == "EUR"
    assert [d["id"] for d in state["plan"]["devices"]] == ["battery1", "ev1"]
    assert state["plan"]["devices"][0]["kind"] == "battery"
    assert len(state["plan"]["forecast"]) == 24 and state["plan"]["totals"]["load_kwh"] == 9.6
    assert state["ev"] == {"target_soc": 80, "ready_by": "07:00"}
    assert state["control"]["route"] == "none" and state["control"]["action"] == "hold"
    assert "log" not in state["control"]
    assert client.get("/api/state").json()["integration"]["connected"]


def test_installing_the_integration_replaces_the_plain_states(client):
    set_up(client)
    assert "sensor.ha_eos_battery1_mode" in fake_ha.STATES
    headers = token(client)
    assert "sensor.ha_eos_battery1_mode" not in fake_ha.STATES
    runs = len(fake_eos.STATE["runs"])
    assert client.post("/integration/replan", headers=headers).json() == {"ok": True}
    for _ in range(100):  # the planning loop wakes up and runs in the background
        if len(fake_eos.STATE["runs"]) > runs and not client.app.state.runtime.run_lock.locked():
            break
        time.sleep(0.05)
    assert len(fake_eos.STATE["runs"]) == runs + 1
    # a run with the integration in place writes no plain states
    assert "sensor.ha_eos_battery1_mode" not in fake_ha.STATES


def test_restart_is_a_service_call_on_request(client):
    set_up(client)
    token(client)
    assert fake_ha.SERVICE_CALLS == []
    answer = client.post("/api/integration/restart").json()
    assert answer["step"] == "confirm"
    assert fake_ha.SERVICE_CALLS == [("homeassistant", "restart", {})]


def test_car_goals_can_be_changed_from_home_assistant(client):
    set_up(client)
    headers = token(client)
    answer = client.post("/integration/ev", json={"target_soc": 100, "ready_by": "6:30"},
                         headers=headers)
    assert answer.json() == {"ok": True, "ev": {"target_soc": 100, "ready_by": "06:30"}}
    car = fake_eos.STATE["config"]["devices"]["electric_vehicles"]["ev1"]
    assert car["min_soc_percentage"] == 100 and "T06:30:00" in car["min_soc_deadline_datetime"]
    assert client.get("/api/state").json()["answers"]["ev"]["target_soc"] == 100
    bad = client.post("/integration/ev", json={"target_soc": 500}, headers=headers)
    assert bad.status_code == 422 and bad.json()["errors"] == {"target_soc": "range"}


def test_control_step_checks_evcc(client, servers):
    set_up(client)
    step = {"route": "evcc", "stage": "dry_run"}
    gone = client.post("/api/step/control", json={"values": {**step, "evcc_url": "http://127.0.0.1:9"}})
    assert gone.status_code == 422 and gone.json()["errors"] == {"evcc_url": "evcc_unreachable"}
    odd = client.post("/api/step/control", json={"values": {**step, "evcc_url": "evcc"}})
    assert odd.json()["errors"] == {"evcc_url": "url"}

    fake_evcc.BATTERY["controllable"] = False
    fixed = client.post("/api/step/control", json={"values": {**step, "evcc_url": servers["evcc"]}})
    assert fixed.json()["errors"] == {"evcc_url": "evcc_not_controllable"}
    fake_evcc.STATE["battery"] = None
    none = client.post("/api/step/control", json={"values": {**step, "evcc_url": servers["evcc"]}})
    assert none.json()["errors"] == {"evcc_url": "evcc_no_battery"}

    fake_evcc.reset()
    good = client.post("/api/step/control", json={"values": {**step, "evcc_url": servers["evcc"] + "/"}})
    assert good.status_code == 200
    saved = client.get("/api/state").json()["answers"]["control"]
    assert saved["evcc_url"] == servers["evcc"] and saved["supported"] == ["normal", "hold", "charge"]
    status = client.get("/api/control").json()
    assert (status["route"], status["stage"], status["action"]) == ("evcc", "dry_run", "hold")
    assert status["log"][0]["action"] == "hold" and fake_evcc.CALLS == []  # saving sends nothing


def test_stage_can_be_switched_from_home_assistant(client, servers):
    set_up(client)
    headers = token(client)
    early = client.post("/integration/control", json={"stage": "active"}, headers=headers)
    assert early.status_code == 409 and early.json()["code"] == "not_configured"
    client.post("/api/step/control", json={"values": {
        "route": "ha", "stage": "dry_run", "action_normal": "script.akku_normal",
        "action_hold": "script.akku_sperren", "action_charge": "scene.akku_netzladen"}})
    answer = client.post("/integration/control", json={"stage": "active"}, headers=headers).json()
    assert answer["control"]["stage"] == "active" and answer["control"]["entities"] == {
        "normal": "script.akku_normal", "hold": "script.akku_sperren",
        "charge": "scene.akku_netzladen"}
    assert client.post("/integration/control", json={"stage": "full"}, headers=headers).status_code == 422
    assert client.get("/api/state").json()["answers"]["control"]["stage"] == "active"


def test_entity_route_needs_normal_and_hold(client):
    set_up(client)
    answer = client.post("/api/step/control", json={"values": {"route": "ha", "stage": "dry_run"}})
    assert answer.json()["errors"] == {"action_normal": "required", "action_hold": "required"}
    offered = client.get("/api/entities", params={"field": "action_hold"}).json()["entities"]
    assert {e["entity_id"] for e in offered} == {
        "script.akku_normal", "script.akku_sperren", "scene.akku_netzladen"}
    assert all(e["check"]["code"] == "action_ok" for e in offered)  # "unknown" scene is fine


def test_a_sudden_zero_is_held_back(client):
    set_up(client)
    soc = lambda: [m["value"] for m in fake_eos.STATE["measurements"]  # noqa: E731
                   if m["key"] == "battery1-soc-factor"]
    assert soc() == [0.41]
    fake_ha.STATES["sensor.speicher_soc"]["state"] = "0"
    try:
        client.get("/api/entities", params={"field": "soc_entity"})  # nothing cached past here
        client.app.state.ha_cache_clear()
        for _ in range(2):
            held = client.post("/api/finish").json()["measurements"]
            assert next(m for m in held if m["key"] == "battery1-soc-factor")["held_back"]
            client.app.state.ha_cache_clear()
        assert soc() == [0.41]
        client.post("/api/finish")  # still zero in the third round: now it is believed
        assert soc() == [0.41, 0.0]
    finally:
        fake_ha.STATES["sensor.speicher_soc"]["state"] = "41"


def test_a_failed_run_is_reported(client):
    set_up(client)
    fake_eos.STATE["fail_run"] = True
    answer = client.post("/api/finish")
    assert answer.status_code == 502 and "PV" in answer.json()["error"]
    assert client.get("/api/state").json()["last_run"]["ok"] is False
