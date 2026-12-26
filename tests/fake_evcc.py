"""A tiny stand-in for evcc: one controllable home battery, calls are recorded."""

from fastapi import FastAPI, HTTPException

app = FastAPI()
CALLS: list[str] = []
BATTERY = {"title": "Hausakku", "soc": 50, "controllable": True,
           "modes": ["normal", "holddischarge", "charge"]}
STATE = {"version": "0.320.0", "battery": {"soc": 50, "devices": [BATTERY]}, "password": False}


def reset() -> None:
    CALLS.clear()
    BATTERY.update(controllable=True, modes=["normal", "holddischarge", "charge"])
    STATE.update(battery={"soc": 50, "devices": [BATTERY]}, password=False)


@app.get("/api/state")
async def state():
    return {key: value for key, value in STATE.items() if key != "password"}


@app.post("/api/batterymode/{mode}")
async def set_mode(mode: str):
    if STATE["password"]:
        raise HTTPException(401)
    if mode not in ("unknown", "normal", "holddischarge", "charge", "holdcharge", "discharge"):
        raise HTTPException(400)
    CALLS.append(mode)
    return 1


@app.delete("/api/batterymode")
async def release():
    CALLS.append("released")
    return 0


@app.get("/calls")
async def calls():
    """For local runs: what was sent so far."""
    return CALLS
