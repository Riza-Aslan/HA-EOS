import asyncio
from datetime import timedelta

import pytest
from homeassistant.config_entries import SOURCE_HASSIO, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.service_info.hassio import HassioServiceInfo
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.ha_eos.const import DOMAIN
from tests import fake_eos, fake_evcc

ACTIONS = {"route": "ha", "stage": "active", "action_normal": "script.akku_normal",
           "action_hold": "switch.akku_sperre", "action_charge": "input_boolean.netzladen"}


async def connect(hass: HomeAssistant, addon, setup=True, **extra) -> MockConfigEntry:
    if setup:
        await hass.async_add_executor_job(lambda: addon.set_up(**extra))
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, title="HA-EOS",
                            data={"url": addon.url, "token": addon.token})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def poll(hass: HomeAssistant, entry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def settled(addon) -> None:
    """Wait until the add-on's planning loop is idle and stays idle."""
    quiet = 0
    for _ in range(400):
        busy = addon.runtime.wake.is_set() or addon.runtime.run_lock.locked()
        quiet = 0 if busy else quiet + 1
        if quiet >= 10:
            return
        await asyncio.sleep(0.03)
    raise AssertionError("the planning loop did not come to rest")


async def test_found_through_the_add_on(hass: HomeAssistant, addon):
    await hass.async_add_executor_job(addon.set_up)
    host, port = addon.url.removeprefix("http://").split(":")
    info = HassioServiceInfo(config={"host": host, "port": int(port), "token": addon.token},
                             name="HA-EOS", slug="abcd1234_ha_eos", uuid="abc")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_HASSIO}, data=info)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "hassio_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"url": addon.url, "token": addon.token}
    await hass.async_block_till_done()

    # a second announcement (say, a new token) updates the entry instead of asking again
    info = HassioServiceInfo(config={"host": host, "port": int(port), "token": "new"},
                             name="HA-EOS", slug="abcd1234_ha_eos", uuid="def")
    again = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_HASSIO}, data=info)
    assert again["type"] is FlowResultType.ABORT and again["reason"] == "already_configured"
    assert hass.config_entries.async_entries(DOMAIN)[0].data["token"] == "new"


async def test_by_hand_with_wrong_and_right_token(hass: HomeAssistant, addon):
    await hass.async_add_executor_job(addon.set_up)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": addon.url + "/", "token": "wrong"})
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": "http://127.0.0.1:9", "token": addon.token})
    assert result["errors"] == {"base": "cannot_connect"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"url": addon.url + "/", "token": addon.token})
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["data"]["url"] == addon.url


async def test_entities(hass: HomeAssistant, addon):
    entry = await connect(hass, addon)
    state = lambda entity_id: hass.states.get(entity_id)  # noqa: E731
    # the ids the add-on used for its plain states are kept
    battery = state("sensor.ha_eos_battery1_mode")
    assert battery.state == "non_export" and battery.attributes["next_mode"] == "self_consumption"
    assert state("sensor.ha_eos_ev1_mode").state == "idle"
    action = state("sensor.ha_eos_battery_action")
    assert action.state == "hold" and action.attributes["eos_mode"] == "non_export"
    assert action.attributes["route"] == "none"
    assert float(state("sensor.ha_eos_plan_load").state) == 9.6
    assert state("sensor.ha_eos_plan_costs").attributes["unit_of_measurement"] == "EUR"
    assert len(state("sensor.ha_eos_last_plan").attributes["forecast"]) == 24
    assert state("binary_sensor.ha_eos_problem").state == "off"
    assert state("select.ha_eos_control_stage").state == "unavailable"  # no control step yet
    assert state("number.ha_eos_ev_target_soc").state == "80"
    assert state("time.ha_eos_ev_ready_by").state == "07:00:00"
    registry = er.async_get(hass)
    ids = {e.unique_id for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert {"ha_eos_battery1_mode", "ha_eos_ev1_mode", "ha_eos_battery_action", "ha_eos_problem",
            "ha_eos_replan", "ha_eos_control_stage", "ha_eos_ev_target_soc"} <= ids
    assert addon.http.get("/api/state").json()["integration"]["step"] == "connected"


async def test_car_and_replan_from_home_assistant(hass: HomeAssistant, addon):
    entry = await connect(hass, addon)
    await hass.services.async_call("number", "set_value", {
        "entity_id": "number.ha_eos_ev_target_soc", "value": 100}, blocking=True)
    await hass.services.async_call("time", "set_value", {
        "entity_id": "time.ha_eos_ev_ready_by", "time": "06:30:00"}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get("number.ha_eos_ev_target_soc").state == "100"
    assert hass.states.get("time.ha_eos_ev_ready_by").state == "06:30:00"
    car = fake_eos.STATE["config"]["devices"]["electric_vehicles"]["ev1"]
    assert car["min_soc_percentage"] == 100 and "T06:30:00" in car["min_soc_deadline_datetime"]

    await settled(addon)  # changing the car's goals already asked for new plans
    runs = len(fake_eos.STATE["runs"])
    await hass.services.async_call("button", "press", {"entity_id": "button.ha_eos_replan"},
                                   blocking=True)
    for _ in range(100):
        if len(fake_eos.STATE["runs"]) > runs:
            break
        await asyncio.sleep(0.05)
    await settled(addon)
    assert len(fake_eos.STATE["runs"]) == runs + 1
    assert entry.state.name == "LOADED"


async def test_stage_select_drives_evcc_control(hass: HomeAssistant, addon, servers):
    await connect(hass, addon, control={"route": "evcc", "evcc_url": servers["evcc"],
                                        "stage": "dry_run"})
    select = hass.states.get("select.ha_eos_control_stage")
    assert select.state == "dry_run" and select.attributes["options"] == ["off", "dry_run", "active"]
    await hass.services.async_call("select", "select_option", {
        "entity_id": "select.ha_eos_control_stage", "option": "active"}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get("select.ha_eos_control_stage").state == "active"
    assert addon.http.get("/api/control").json()["stage"] == "active"
    assert hass.states.get("sensor.ha_eos_battery_action").attributes["route"] == "evcc"
    assert fake_evcc.CALLS == []  # the add-on's control loop sends, not the integration


async def test_actions_are_triggered_in_home_assistant(hass: HomeAssistant, addon):
    script = async_mock_service(hass, "script", "turn_on")
    switch_on = async_mock_service(hass, "switch", "turn_on")
    switch_off = async_mock_service(hass, "switch", "turn_off")
    bool_on = async_mock_service(hass, "input_boolean", "turn_on")
    bool_off = async_mock_service(hass, "input_boolean", "turn_off")
    entry = await connect(hass, addon)
    # entities are checked against Home Assistant by the add-on's picker, not on save
    assert addon.post("/api/step/control", {"values": ACTIONS}).status_code == 200

    await poll(hass, entry)  # plan says non_export -> hold
    assert [c.data["entity_id"] for c in switch_on] == ["switch.akku_sperre"]
    assert [c.data["entity_id"] for c in bool_off] == ["input_boolean.netzladen"]
    assert script == [] and bool_on == []
    assert hass.states.get("sensor.ha_eos_battery_action").attributes["triggered"] == "hold"
    await poll(hass, entry)  # nothing changed: nothing is triggered twice
    assert len(switch_on) == 1

    fake_eos.STATE["battery_modes"] = ["FORCED_CHARGE"]
    assert addon.post("/api/finish").status_code == 200
    await poll(hass, entry)
    assert [c.data["entity_id"] for c in bool_on] == ["input_boolean.netzladen"]
    assert [c.data["entity_id"] for c in switch_off] == ["switch.akku_sperre"]

    fake_eos.STATE["battery_modes"] = ["SELF_CONSUMPTION"]
    assert addon.post("/api/finish").status_code == 200
    await poll(hass, entry)
    assert [c.data["entity_id"] for c in script] == ["script.akku_normal"]
    assert len(switch_off) == 2 and len(bool_off) == 2  # both latches released


async def test_dry_run_triggers_nothing(hass: HomeAssistant, addon):
    switch_on = async_mock_service(hass, "switch", "turn_on")
    entry = await connect(hass, addon)
    addon.post("/api/step/control", {"values": {**ACTIONS, "stage": "dry_run"}})
    await poll(hass, entry)
    assert switch_on == [] and hass.states.get("sensor.ha_eos_battery_action").state == "hold"
    assert addon.http.get("/api/control").json()["log"][0]["action"] == "hold"


async def test_battery_returns_to_normal_when_the_add_on_goes_silent(hass: HomeAssistant, addon):
    script = async_mock_service(hass, "script", "turn_on")
    async_mock_service(hass, "switch", "turn_on")
    async_mock_service(hass, "switch", "turn_off")
    async_mock_service(hass, "input_boolean", "turn_off")
    entry = await connect(hass, addon)
    addon.post("/api/step/control", {"values": ACTIONS})
    await poll(hass, entry)
    coordinator = entry.runtime_data
    assert coordinator.executed == "hold"

    async def gone():
        from custom_components.ha_eos.api import EosAddonError
        raise EosAddonError("add-on stopped")

    coordinator.client.state = gone
    await poll(hass, entry)
    assert script == []  # a short outage changes nothing
    coordinator._last_answer -= timedelta(minutes=11)
    await poll(hass, entry)
    assert [c.data["entity_id"] for c in script] == ["script.akku_normal"]
    assert coordinator.executed == "normal"
    assert hass.states.get("sensor.ha_eos_battery_action").state == "unavailable"


async def test_switching_control_off_releases_the_battery(hass: HomeAssistant, addon):
    script = async_mock_service(hass, "script", "turn_on")
    for domain, service in (("switch", "turn_on"), ("switch", "turn_off"),
                            ("input_boolean", "turn_off")):
        async_mock_service(hass, domain, service)
    entry = await connect(hass, addon)
    addon.post("/api/step/control", {"values": ACTIONS})
    await poll(hass, entry)
    await hass.services.async_call("select", "select_option", {
        "entity_id": "select.ha_eos_control_stage", "option": "off"}, blocking=True)
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in script] == ["script.akku_normal"]


async def test_problem_sensor_and_failed_trigger(hass: HomeAssistant, addon):
    entry = await connect(hass, addon)
    fake_eos.STATE["fail_run"] = True
    addon.post("/api/finish")
    await poll(hass, entry)
    problem = hass.states.get("binary_sensor.ha_eos_problem")
    assert problem.state == "on" and problem.attributes["cause"] == "run_failed"
    assert "PV" in problem.attributes["detail"]
    fake_eos.STATE["fail_run"] = False
    addon.post("/api/finish")
    await poll(hass, entry)
    assert hass.states.get("binary_sensor.ha_eos_problem").state == "off"

    # the chosen script does not exist: reported, and tried again on the next poll
    addon.post("/api/step/control", {"values": ACTIONS})
    await poll(hass, entry)
    problem = hass.states.get("binary_sensor.ha_eos_problem")
    assert problem.attributes["cause"] == "control_failed"
    assert entry.runtime_data.executed is None


async def test_restart_issue_after_add_on_update(hass: HomeAssistant, addon):
    entry = await connect(hass, addon)
    registry = ir.async_get(hass)
    assert registry.async_get_issue(DOMAIN, "restart_required") is None
    entry.runtime_data.client._headers["X-HA-EOS-Integration"] = "0.0.1"  # an older copy runs
    await poll(hass, entry)
    await poll(hass, entry)
    assert registry.async_get_issue(DOMAIN, "restart_required") is not None
    assert addon.http.get("/api/state").json()["integration"]["step"] == "restart"


async def test_wrong_token_asks_for_a_new_one(hass: HomeAssistant, addon):
    await hass.async_add_executor_job(addon.set_up)
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data={"url": addon.url, "token": "old"})
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert flows and flows[0]["context"]["source"] == "reauth"
    result = await hass.config_entries.flow.async_configure(flows[0]["flow_id"], {"token": addon.token})
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.data["token"] == addon.token and entry.state.name == "LOADED"


async def test_unfinished_setup_is_a_problem_not_a_crash(hass: HomeAssistant, addon):
    assert addon.post("/api/integration/install").json()["ok"]
    addon.token = addon.app.state.runtime_token()
    await connect(hass, addon, setup=False)
    problem = hass.states.get("binary_sensor.ha_eos_problem")
    assert problem.state == "on" and problem.attributes["cause"] == "setup_unfinished"
    assert hass.states.get("sensor.ha_eos_battery_action").state == "normal"
    assert hass.states.get("sensor.ha_eos_battery1_mode") is None
    with pytest.raises(HomeAssistantError, match="not_finished"):
        await hass.services.async_call("button", "press", {"entity_id": "button.ha_eos_replan"},
                                       blocking=True)


async def test_diagnostics_leave_the_token_out(hass: HomeAssistant, addon):
    from custom_components.ha_eos.diagnostics import async_get_config_entry_diagnostics

    entry = await connect(hass, addon)
    dump = await async_get_config_entry_diagnostics(hass, entry)
    assert addon.token not in str(dump) and dump["state"]["plan"]["forecast"] == 24
