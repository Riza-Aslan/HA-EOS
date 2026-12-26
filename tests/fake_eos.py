"""A tiny stand-in for the EOS server, for local runs and tests.

It keeps the configuration it is given and answers every run with a plan built
from STATE. Shapes follow EOS 0.4.0rc6. Start: uvicorn tests.fake_eos:app --port 18503
"""

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Request

app = FastAPI()

STATE: dict[str, Any] = {}


def reset() -> None:
    STATE.clear()
    STATE.update({
        "config": {"ems": {"mode": "OPTIMIZATION"},
                   "optimization": {"horizon_hours": 24, "interval_sec": 3600}},
        "measurements": [],
        "runs": [],
        "plan": None,
        "battery_modes": ["NON_EXPORT", "SELF_CONSUMPTION", "FORCED_CHARGE"],
        "fail_run": False,
    })


reset()


def _walk(path: str, create: bool = False) -> tuple[dict, str]:
    node = STATE["config"]
    *parents, leaf = path.split("/")
    for part in parents:
        if part not in node:
            if not create:
                raise HTTPException(404)
            node[part] = {}
        node = node[part]
    return node, leaf


def build_plan(now: datetime) -> dict[str, Any]:
    start = now.replace(minute=0, second=0, microsecond=0)
    instructions = []
    if (STATE["config"].get("devices") or {}).get("batteries"):
        for index, mode in enumerate(STATE["battery_modes"]):
            instructions.append({"resource_id": "battery1", "actuator_id": "battery1",
                                 "execution_time": (start + timedelta(hours=3 * index)).isoformat(),
                                 "operation_mode_id": mode, "operation_mode_factor": 1.0})
    if (STATE["config"].get("devices") or {}).get("electric_vehicles"):
        available = (STATE["runs"][-1].get("vehicle_available") or {}).get("ev1", [True])
        instructions.append({"resource_id": "ev1", "execution_time": start.isoformat(),
                             "operation_mode_id": "IDLE", "operation_mode_factor": 1.0})
        if available[0]:
            instructions.append({"resource_id": "ev1",
                                 "execution_time": (start + timedelta(hours=2)).isoformat(),
                                 "operation_mode_id": "GRID_SUPPORT_IMPORT",
                                 "operation_mode_factor": 0.4})
    return {"id": f"plan-{len(STATE['runs'])}", "instructions": instructions,
            "valid_until": (start + timedelta(hours=24)).isoformat()}


def build_solution(now: datetime) -> dict[str, Any]:
    start = now.replace(minute=0, second=0, microsecond=0)
    solved, predicted = {}, {}
    for hour in range(24):
        stamp = (start + timedelta(hours=hour)).isoformat()
        sun = max(0, 1500 - abs(12 - hour) * 300)
        solved[stamp] = {"load_energy_wh": 400.0, "grid_consumption_energy_wh": max(0, 400 - sun),
                         "grid_feedin_energy_wh": max(0, sun - 900), "costs_amt": 0.1,
                         "revenue_amt": 0.02, "battery1_soc_factor": 0.2 + hour / 60}
        predicted[stamp] = {"pvforecast_ac_energy_wh": float(sun), "elec_price_amt_kwh": 0.3,
                            "feed_in_tariff_amt_kwh": 0.08}
    return {"solution": {"data": solved}, "prediction": {"data": predicted}}


@app.get("/v1/health")
async def health():
    return {"status": "alive", "version": "0.4.0rc6"}


@app.get("/v1/config/{path:path}")
async def get_config(path: str):
    node, leaf = _walk(path)
    if leaf not in node:
        raise HTTPException(404)
    return node[leaf]


@app.put("/v1/config/{path:path}")
async def put_config(path: str, request: Request):
    node, leaf = _walk(path, create=True)
    # A value of null arrives as an empty body, as with the real server.
    node[leaf] = await request.json() if await request.body() else None
    return node[leaf]


@app.put("/v1/measurement/value")
async def measurement(key: str, value: float, datetime: str):
    STATE["measurements"].append({"key": key, "value": value})
    return {}


@app.post("/v1/energy-management/run")
async def run(request: Request):
    if STATE["fail_run"]:
        raise HTTPException(400, "Missing or invalid PV within the control horizon")
    STATE["runs"].append(await request.json())
    now = datetime.now(timezone.utc)
    STATE["plan"], STATE["solution"] = build_plan(now), build_solution(now)
    return {}


@app.get("/v1/energy-management/plan")
async def plan():
    if STATE["plan"] is None:
        raise HTTPException(404)
    return STATE["plan"]


@app.get("/v1/energy-management/optimization/solution")
async def solution():
    if STATE["plan"] is None:
        raise HTTPException(404)
    return STATE["solution"]
