import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from ha_eos import control
from ha_eos.runtime import Runtime
from tests import fake_evcc

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
BATTERY = {"plant": {"has_battery": True}}
EVCC = {**BATTERY, "control": {"route": "evcc", "evcc_url": "http://evcc", "stage": "active",
                               "supported": ["normal", "hold", "charge"]}}


def planned(mode, at=NOW - timedelta(minutes=5), age=timedelta(minutes=1)):
    runtime = Runtime()
    runtime.plan = {"instructions": [{"resource_id": "battery1", "execution_time": at.isoformat(),
                                      "operation_mode_id": mode, "operation_mode_factor": 1.0}]}
    runtime.plan_at = NOW - age
    return runtime


@pytest.mark.parametrize("mode, action", [
    ("SELF_CONSUMPTION", "normal"), ("NON_EXPORT", "hold"), ("IDLE", "hold"),
    ("FORCED_CHARGE", "charge"), ("GRID_SUPPORT_EXPORT", "discharge"), ("SOMETHING_NEW", "normal"),
])
def test_modes_become_actions(mode, action):
    assert control.wanted(planned(mode), NOW)[0] == action


def test_without_a_fresh_plan_the_battery_runs_normally():
    assert control.wanted(Runtime(), NOW) == ("normal", None, "no_plan")
    assert control.wanted(planned("FORCED_CHARGE", age=timedelta(minutes=30)), NOW) == (
        "normal", None, "stale")
    not_yet = planned("FORCED_CHARGE", at=NOW + timedelta(hours=1))
    assert control.wanted(not_yet, NOW)[0] == "normal"


def test_unsupported_actions_fall_back_to_the_nearest():
    assert control.resolve("discharge", ["normal", "hold", "charge"]) == "normal"
    assert control.resolve("charge", ["normal", "hold"]) == "hold"
    assert control.resolve("hold", ["normal"]) == "normal"


def test_settings_need_a_battery_and_a_route():
    assert control.settings({})["route"] == "none"
    assert control.settings({"control": EVCC["control"]})["route"] == "none"  # no battery
    by_entities = {**BATTERY, "control": {"route": "ha", "stage": "dry_run",
                                          "action_normal": "script.a", "action_hold": "script.b"}}
    assert control.settings(by_entities)["supported"] == ["normal", "hold"]


def test_decide_logs_changes_only():
    runtime = planned("NON_EXPORT")
    dry = {**BATTERY, "control": {**EVCC["control"], "stage": "dry_run"}}
    for _ in range(3):
        state = control.decide(runtime, dry, NOW)
    assert (state.action, state.mode, state.stage) == ("hold", "non_export", "dry_run")
    assert len(state.log) == 1 and state.log[0]["action"] == "hold"
    runtime.plan["instructions"][0]["operation_mode_id"] = "SELF_CONSUMPTION"
    assert control.decide(runtime, dry, NOW).action == "normal" and len(state.log) == 2


def test_evcc_battery_shapes():
    new = {"version": "0.320.0", "battery": {"devices": [
        {"title": "A", "controllable": True, "modes": ["normal", "holddischarge", "charge"]},
        {"title": "B", "controllable": False}]}}
    assert control.evcc_battery(new) == {
        "version": "0.320.0", "batteries": 2, "controllable": True, "titles": ["A", "B"],
        "actions": ["normal", "hold", "charge"]}
    old = {"battery": [{"soc": 40, "controllable": True}]}  # list, no modes listed
    assert control.evcc_battery(old)["actions"] == ["normal", "hold", "charge"]
    assert control.evcc_battery({"battery": None})["batteries"] == 0
    assert control.evcc_battery({"battery": [{"soc": 40}]})["controllable"] is False


def test_evcc_is_only_touched_when_active(servers):
    async def scenario():
        evcc = control.Evcc(servers["evcc"])
        runtime = planned("NON_EXPORT")
        dry = {**BATTERY, "control": {**EVCC["control"], "stage": "dry_run"}}

        control.decide(runtime, dry, NOW)
        await control.carry_out(runtime, dry, evcc)
        assert fake_evcc.CALLS == [] and runtime.control.applied is None

        for _ in range(2):  # sent every round, evcc forgets it after 60 seconds
            control.decide(runtime, EVCC, NOW)
            await control.carry_out(runtime, EVCC, evcc)
        assert fake_evcc.CALLS == ["holddischarge", "holddischarge"]
        assert runtime.control.applied is True and runtime.control.holding

        # "normal" hands the battery back once instead of forcing evcc's normal mode
        runtime.plan["instructions"][0]["operation_mode_id"] = "SELF_CONSUMPTION"
        for _ in range(2):
            control.decide(runtime, EVCC, NOW)
            await control.carry_out(runtime, EVCC, evcc)
        assert fake_evcc.CALLS == ["holddischarge", "holddischarge", "released"]

        # switching the stage off while holding lets go as well
        runtime.plan["instructions"][0]["operation_mode_id"] = "FORCED_CHARGE"
        control.decide(runtime, EVCC, NOW)
        await control.carry_out(runtime, EVCC, evcc)
        control.decide(runtime, dry, NOW)
        await control.carry_out(runtime, dry, evcc)
        assert fake_evcc.CALLS[-2:] == ["charge", "released"] and not runtime.control.holding
        await evcc.close()

    fake_evcc.reset()
    asyncio.run(scenario())


def test_evcc_errors_are_reported_not_raised(servers):
    async def scenario():
        runtime = planned("NON_EXPORT")
        control.decide(runtime, EVCC, NOW)
        gone = control.Evcc("http://127.0.0.1:9", timeout=1)
        await control.carry_out(runtime, EVCC, gone)
        assert runtime.control.applied is False and "evcc_unreachable" in runtime.control.error
        await gone.close()

        fake_evcc.STATE["password"] = True
        locked = control.Evcc(servers["evcc"])
        await control.carry_out(runtime, EVCC, locked)
        assert "evcc_auth" in runtime.control.error
        await locked.close()

    fake_evcc.reset()
    asyncio.run(scenario())
    fake_evcc.reset()
