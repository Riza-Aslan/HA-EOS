"""A tiny stand-in for Home Assistant, for local runs and tests.

Start: uvicorn tests.fake_ha:app --port 18123
Then run the assistant with HA_EOS_HA_URL=http://127.0.0.1:18123/api,
HA_EOS_HA_WS_URL=ws://127.0.0.1:18123/api/websocket and HA_EOS_HA_TOKEN=test.
"""

from datetime import datetime, timezone

from fastapi import FastAPI, Header, HTTPException, Request, WebSocket

TOKEN = "test"
NOW = datetime.now(timezone.utc).isoformat()


def sensor(entity_id, state, unit, name, device_class=None, state_class=None):
    attributes = {"friendly_name": name, "unit_of_measurement": unit}
    if device_class:
        attributes["device_class"] = device_class
    if state_class:
        attributes["state_class"] = state_class
    return {"entity_id": entity_id, "state": state, "attributes": attributes,
            "last_updated": NOW, "last_reported": NOW}


STATES = {s["entity_id"]: s for s in [
    sensor("sensor.speicher_soc", "41", "%", "Speicher Ladestand", "battery", "measurement"),
    sensor("sensor.speicher_soc_kaputt", "unavailable", "%", "Speicher alt", "battery"),
    sensor("sensor.luftfeuchte_bad", "63", "%", "Bad Luftfeuchte", "humidity"),
    sensor("sensor.netzbezug_gesamt", "8123.4", "kWh", "Netzbezug gesamt", "energy", "total_increasing"),
    sensor("sensor.einspeisung_gesamt", "4567000", "Wh", "Einspeisung gesamt", "energy", "total_increasing"),
    sensor("sensor.pv_ertrag_gesamt", "12.5", "MWh", "PV Ertrag gesamt", "energy", "total_increasing"),
    sensor("sensor.hausverbrauch_gesamt", "20444.1", "kWh", "Hausverbrauch gesamt", "energy", "total_increasing"),
    sensor("sensor.pv_ertrag_heute", "3.2", "kWh", "PV Ertrag heute", "energy", "measurement"),
    sensor("sensor.netz_leistung", "512", "W", "Netz Leistung", "power", "measurement"),
    sensor("sensor.auto_soc", "30", "%", "Auto Ladestand", "battery", "measurement"),
    {"entity_id": "binary_sensor.auto_angesteckt", "state": "on",
     "attributes": {"friendly_name": "Auto angesteckt", "device_class": "plug"},
     "last_updated": NOW, "last_reported": NOW},
    {"entity_id": "script.akku_normal", "state": "off",
     "attributes": {"friendly_name": "Akku normal"}, "last_updated": NOW},
    {"entity_id": "script.akku_sperren", "state": "off",
     "attributes": {"friendly_name": "Akku Entladen sperren"}, "last_updated": NOW},
    {"entity_id": "scene.akku_netzladen", "state": "unknown",
     "attributes": {"friendly_name": "Akku Netzladen"}, "last_updated": NOW},
    sensor("sensor.boese", "1", "kWh", "<img src=x onerror=alert(1)>", "energy", "total_increasing"),
]}
ENERGY = {"energy_sources": [
    {"type": "grid", "stat_energy_from": "sensor.netzbezug_gesamt",
     "stat_energy_to": "sensor.einspeisung_gesamt"},
    {"type": "solar", "stat_energy_from": "sensor.pv_ertrag_gesamt"},
]}
WS = {
    "config/entity_registry/list": [
        {"entity_id": "sensor.speicher_soc", "device_id": "d1", "area_id": None},
        {"entity_id": "sensor.luftfeuchte_bad", "device_id": None, "area_id": "bad"},
    ],
    "config/device_registry/list": [{"id": "d1", "name": "Wechselrichter", "area_id": "keller"}],
    "config/area_registry/list": [{"area_id": "keller", "name": "Keller"},
                                  {"area_id": "bad", "name": "Bad"}],
    "energy/get_prefs": ENERGY,
}

app = FastAPI()


def check(authorization):
    if authorization != f"Bearer {TOKEN}":
        raise HTTPException(401)


@app.get("/api/config")
async def config(authorization: str = Header("")):
    check(authorization)
    return {"latitude": 52.52, "longitude": 13.405, "currency": "EUR",
            "location_name": "Zuhause", "time_zone": "Europe/Berlin"}


@app.get("/api/states")
async def states(authorization: str = Header("")):
    check(authorization)
    return list(STATES.values())


@app.post("/api/states/{entity_id}")
async def set_state(entity_id: str, request: Request, authorization: str = Header("")):
    check(authorization)
    STATES[entity_id] = {"entity_id": entity_id, **(await request.json())}
    return STATES[entity_id]


@app.delete("/api/states/{entity_id}")
async def remove_state(entity_id: str, authorization: str = Header("")):
    check(authorization)
    if STATES.pop(entity_id, None) is None:
        raise HTTPException(404)
    return {}


SERVICE_CALLS: list[tuple[str, str, dict]] = []
DISCOVERY: list[dict] = []


@app.post("/api/services/{domain}/{service}")
async def call_service(domain: str, service: str, request: Request,
                       authorization: str = Header("")):
    check(authorization)
    SERVICE_CALLS.append((domain, service, await request.json()))
    return []


@app.post("/discovery")
async def discovery(request: Request, authorization: str = Header("")):
    """The Supervisor's endpoint, here for convenience."""
    if authorization not in ("Bearer supervisor", f"Bearer {TOKEN}"):
        raise HTTPException(401)
    DISCOVERY.append(await request.json())
    return {"result": "ok", "data": {"uuid": "0123456789abcdef0123456789abcdef"}}


@app.delete("/discovery/{uuid}")
async def discovery_remove(uuid: str):
    DISCOVERY.clear()
    return {"result": "ok", "data": {}}


@app.websocket("/api/websocket")
async def websocket(ws: WebSocket):
    await ws.accept()
    await ws.send_json({"type": "auth_required"})
    ok = (await ws.receive_json()).get("access_token") == TOKEN
    await ws.send_json({"type": "auth_ok" if ok else "auth_invalid"})
    while ok:
        try:
            message = await ws.receive_json()
        except Exception:
            return
        result = WS.get(message.get("type"))
        await ws.send_json({"id": message.get("id"), "type": "result",
                            "success": result is not None, "result": result})
