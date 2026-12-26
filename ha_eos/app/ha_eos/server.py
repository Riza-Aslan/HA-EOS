"""Web server of the add-on: assistant API, static UI, proxy to EOSdash,
and the interface for the Home Assistant integration."""

from __future__ import annotations

import asyncio
import contextlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, bridge, control, entities, eos_config, planview, units, wizard
from .eos_api import EosApi, EosError
from .ha import HaApi, HaError, energy_suggestions
from .link import Link, LinkError
from .runtime import Runtime
from .settings import Settings
from .store import Store

HERE = Path(__file__).parent
INGRESS_PEERS = {"172.30.32.2", "127.0.0.1"}  # Supervisor ingress proxy, local health check
LANGUAGES = ("de", "en")
HOP_HEADERS = {
    "connection", "content-encoding", "content-length", "host", "keep-alive",
    "transfer-encoding", "upgrade", "accept-encoding",
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def create_app(settings: Settings) -> FastAPI:
    eos = EosApi(settings.eos_url)
    ha = HaApi(settings.ha_url, settings.ha_ws_url, settings.ha_token)
    store = Store(settings.data_dir / "state.json")
    runtime = Runtime()
    link = Link(settings, store, runtime)
    dash = httpx.AsyncClient(base_url=settings.eosdash_url, timeout=60)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        link.update_if_managed()
        await link.announce()
        tasks = [
            asyncio.create_task(bridge.run_forever(ha, eos, store, runtime, settings.bridge_interval)),
            asyncio.create_task(control.run_forever(runtime, store, settings.control_interval)),
        ]
        yield
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        await asyncio.gather(eos.close(), ha.close(), dash.aclose())

    app = FastAPI(title="HA-EOS", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.runtime = runtime
    app.state.runtime_token = link.token
    app.state.ha_cache_clear = ha.forget

    @app.middleware("http")
    async def gatekeeper(request: Request, call_next):
        if request.url.path.startswith("/integration/"):
            # The integration runs inside Home Assistant and does not come through
            # ingress. It proves itself with the token from the discovery message.
            if not link.allows(request.headers.get("authorization")):
                return JSONResponse({"detail": "token missing or wrong"}, 401)
            link.seen(request.headers.get("x-ha-eos-integration"))
            return await call_next(request)
        # Everything else has no login of its own: Home Assistant authenticates
        # the user and forwards through the ingress proxy only.
        peer = request.client.host if request.client else ""
        if settings.addon and peer not in INGRESS_PEERS:
            return JSONResponse({"detail": "only reachable through Home Assistant"}, 403)
        return await call_next(request)

    async def ha_context() -> tuple[list[dict], dict[str, Any], dict[str, list[str]]]:
        states = await ha.states()
        try:
            registry = await ha.registry()
        except HaError:
            registry = {}  # names and suggestions are a bonus, states are enough
        return states, registry, energy_suggestions(registry.get("energy") or {})

    async def eos_health() -> dict[str, Any]:
        try:
            return {"ok": True, **(await eos.health())}
        except EosError as err:
            return {"ok": False, "error": str(err)}

    async def write_eos(writes: list[tuple[str, Any]]) -> None:
        for path, value in writes:
            try:
                await eos.put_config(path, value)
            except EosError as err:
                raise EosError(f"{path}: {err}") from err

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(HERE / "static" / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/api/texts/{language}")
    async def texts(language: str) -> Any:
        if language not in LANGUAGES:
            raise HTTPException(404)
        return json.loads((HERE / "translations" / f"{language}.json").read_text("utf-8"))

    @app.get("/api/state")
    async def state() -> dict[str, Any]:
        data = store.load()
        ha_info: dict[str, Any] = {"ok": False}
        try:
            config = await ha.core_config()
            ha_info = {
                "ok": True,
                "latitude": config.get("latitude"),
                "longitude": config.get("longitude"),
                "currency": config.get("currency") or "EUR",
                "location_name": config.get("location_name"),
            }
            runtime.currency = ha_info["currency"]
        except HaError as err:
            ha_info["error"] = str(err)
        return {
            "version": __version__,
            "steps": wizard.progress(data),
            "answers": data["answers"],
            "missing": wizard.missing_required(data),
            "last_run": data["last_run"],
            "finished": data["finished"],
            "eos": await eos_health(),
            "ha": ha_info,
            "integration": link_status_for_ui(),
        }

    @app.get("/api/entities")
    async def list_entities(field: str, q: str = "", all: bool = False) -> dict[str, Any]:
        if field not in entities.FIELD_KINDS:
            raise HTTPException(404, "unknown field")
        try:
            states, registry, suggestions = await ha_context()
        except HaError as err:
            raise HTTPException(502, str(err)) from err
        return {"entities": entities.candidates(field, states, registry, suggestions, q, all)}

    @app.get("/api/entity")
    async def one_entity(field: str, entity_id: str) -> dict[str, Any]:
        if field not in entities.FIELD_KINDS:
            raise HTTPException(404, "unknown field")
        kind = entities.FIELD_KINDS[field][0]
        try:
            states, registry, _ = await ha_context()
        except HaError as err:
            raise HTTPException(502, str(err)) from err
        found = next((e for e in states if e.get("entity_id") == entity_id), None)
        if found is None:
            return {"entity_id": entity_id, "name": entity_id, "device": "", "area": "",
                    "state": None, "unit": "", "check": units.check(kind, None)}
        return entities.describe(kind, found, registry)

    @app.post("/api/step/{step_id}")
    async def save_step(step_id: str, request: Request) -> Any:
        if step_id not in wizard.STEP_IDS:
            raise HTTPException(404, "unknown step")
        data = store.load()
        body = await request.json()
        values = body.get("values") if isinstance(body, dict) else None
        if not isinstance(values, dict):
            raise HTTPException(400, "values missing")
        clean, errors = wizard.validate(step_id, values, data["answers"])
        if step_id == "control" and not errors and clean["route"] == "evcc":
            # Only reads from evcc. What it supports decides which actions exist.
            try:
                battery = await control.probe_evcc(clean["evcc_url"])
            except control.EvccError as err:
                errors["evcc_url"] = err.code
            else:
                if not battery["batteries"]:
                    errors["evcc_url"] = "evcc_no_battery"
                elif not battery["controllable"]:
                    errors["evcc_url"] = "evcc_not_controllable"
                clean["supported"] = battery["actions"]
        if errors:
            return JSONResponse({"ok": False, "errors": errors}, 422)

        async with runtime.config_lock:  # not while a planning round reads the settings
            data = store.load()
            data["answers"][step_id] = clean
            data["done"] = [s for s in data["done"] if s != step_id]
            data["skipped"] = [s for s in data["skipped"] if s != step_id]
            store.save(data)  # keep the input even if EOS is down
            try:
                await write_eos(eos_config.writes_for_step(step_id, data["answers"]))
            except EosError as err:
                return JSONResponse({"ok": False, "eos_error": str(err)}, 502)
            data["done"].append(step_id)
            store.save(data)
        control.decide(runtime, data["answers"], now_utc())
        return {"ok": True}

    @app.post("/api/step/{step_id}/skip")
    async def skip_step(step_id: str) -> dict[str, Any]:
        if step_id not in wizard.STEP_IDS or not wizard.step(step_id).get("optional"):
            raise HTTPException(400, "this step cannot be skipped")
        data = store.load()
        if step_id not in data["done"] and step_id not in data["skipped"]:
            data["skipped"].append(step_id)
            store.save(data)
        return {"ok": True}

    @app.get("/api/plan")
    async def plan() -> Any:
        try:
            return planview.summary(await eos.plan(), await eos.solution(), now_utc())
        except EosError as err:
            raise HTTPException(502, str(err)) from err

    @app.post("/api/finish")
    async def finish() -> Any:
        """Send the current values, run one real optimization, report the result."""
        data = store.load()
        missing = wizard.missing_required(data)
        if missing:
            return JSONResponse({"ok": False, "missing": missing}, 409)
        measurements: list[dict[str, Any]] = []
        try:
            await bridge.hold_eos_timer(eos)
            measurements = await bridge.plan_once(ha, eos, store, runtime)
            result = planview.summary(runtime.plan, runtime.solution, now_utc())
        except (EosError, HaError) as err:
            data = store.load()
            data["last_run"] = {"ok": False, "at": now_utc().isoformat(), "error": str(err)}
            store.save(data)
            return JSONResponse({"ok": False, "error": str(err),
                                 "measurements": measurements}, 502)
        data = store.load()
        data["last_run"] = {"ok": True, "at": now_utc().isoformat()}
        data["finished"] = True  # from now on the bridge plans and EOSdash is the start page
        store.save(data)
        control.decide(runtime, data["answers"], now_utc())
        return {"ok": True, "measurements": measurements, **result}

    # ------------------------------------------------------------ control

    @app.get("/api/control")
    async def control_status() -> dict[str, Any]:
        answers = store.load()["answers"]
        control.decide(runtime, answers, now_utc())
        return control.view(runtime, answers)

    @app.get("/api/control/evcc/detect")
    async def evcc_detect() -> dict[str, Any]:
        found = await control.detect_evcc()
        return {"value": found["url"] if found else None, "battery": found and found["battery"]}

    # ---------------------------------------- the integration, seen from the UI

    def link_problem(err: LinkError) -> JSONResponse:
        return JSONResponse({"ok": False, "code": err.code, "detail": str(err)}, 409)

    @app.get("/api/integration")
    async def integration_status() -> dict[str, Any]:
        return link.status()

    def link_status_for_ui() -> dict[str, Any]:
        # Inside the add-on the token travels through the Supervisor. Standalone
        # the user has to type it into Home Assistant, so it is shown.
        return {**link.status(), "token": None if settings.addon else link.token()}

    @app.post("/api/integration/install")
    async def integration_install(request: Request) -> Any:
        body = await request.json() if await request.body() else {}
        try:
            link.install(force=bool(isinstance(body, dict) and body.get("force")))
        except LinkError as err:
            return link_problem(err)
        # The integration brings entities with the same names; make room for them.
        if ha.configured:
            await bridge.remove_plain_sensors(ha, runtime.plan)
        await link.announce()
        return {"ok": True, **link.status()}

    @app.post("/api/integration/restart")
    async def integration_restart() -> Any:
        """Restart Home Assistant, on the user's click. It loads integrations at start only."""
        link.mark_restarted()
        await link.announce()
        with contextlib.suppress(HaError):  # the answer often gets lost in the restart
            await ha.call_service("homeassistant", "restart")
        return {"ok": True, **link.status()}

    @app.post("/api/integration/restarted")
    async def integration_restarted() -> Any:
        """The user restarted Home Assistant on their own."""
        link.mark_restarted()
        await link.announce()
        return {"ok": True, **link.status()}

    @app.post("/api/integration/remove")
    async def integration_remove() -> Any:
        try:
            await link.withdraw()
            link.remove()
        except LinkError as err:
            return link_problem(err)
        return {"ok": True, **link.status()}

    # ------------------------------------- the integration's own interface

    @app.get("/integration/state")
    async def integration_state() -> dict[str, Any]:
        data = store.load()
        answers, now = data["answers"], now_utc()
        if runtime.currency is None:
            with contextlib.suppress(HaError):
                runtime.currency = (await ha.core_config()).get("currency") or "EUR"
        plan_info = None
        if runtime.plan is not None and runtime.plan_at is not None:
            view = planview.summary(runtime.plan, runtime.solution, now)
            plan_info = {"at": runtime.plan_at.isoformat(), "valid_until": view["valid_until"],
                         "totals": view["totals"], "devices": view["devices"],
                         "forecast": view["rows"]}
        car = eos_config.ev_answers(answers)
        control.decide(runtime, answers, now)
        return {
            "version": __version__,
            "finished": bool(data["finished"]),
            "eos": await eos_health(),
            "last_run": data["last_run"],
            "currency": runtime.currency or "EUR",
            "plan": plan_info,
            "control": {k: v for k, v in control.view(runtime, answers).items() if k != "log"},
            "ev": {"target_soc": car["target_soc"], "ready_by": car["ready_by"]} if car else None,
            "update_pending": link.update_pending(),
        }

    @app.post("/integration/replan")
    async def integration_replan() -> Any:
        if not store.load()["finished"]:
            return JSONResponse({"ok": False, "code": "not_finished"}, 409)
        runtime.wake.set()  # the planning loop starts a round right away
        return {"ok": True}

    @app.post("/integration/control")
    async def integration_control(request: Request) -> Any:
        body = await request.json()
        stage = body.get("stage") if isinstance(body, dict) else None
        data = store.load()
        if control.settings(data["answers"])["route"] == "none":
            return JSONResponse({"ok": False, "code": "not_configured"}, 409)
        if stage not in control.STAGES:
            return JSONResponse({"ok": False, "code": "stage"}, 422)
        async with runtime.config_lock:
            data = store.load()
            data["answers"]["control"]["stage"] = stage
            store.save(data)
        control.decide(runtime, data["answers"], now_utc())
        return {"ok": True, "control": control.view(runtime, data["answers"])}

    @app.post("/integration/ev")
    async def integration_ev(request: Request) -> Any:
        """Change the car's charge target or deadline from Home Assistant."""
        body = await request.json()
        data = store.load()
        car = eos_config.ev_answers(data["answers"])
        if not car or not isinstance(body, dict):
            return JSONResponse({"ok": False, "code": "no_car"}, 409)
        wanted = {key: body[key] for key in ("target_soc", "ready_by") if key in body}
        clean, errors = wizard.validate("ev", {**car, **wanted}, data["answers"])
        if errors:
            return JSONResponse({"ok": False, "errors": errors}, 422)
        async with runtime.config_lock:  # not while a planning round reads the settings
            data = store.load()
            data["answers"]["ev"] = clean
            store.save(data)
            try:
                await write_eos(eos_config.ev_writes(data["answers"], datetime.now().astimezone()))
            except EosError as err:
                return JSONResponse({"ok": False, "eos_error": str(err)}, 502)
        runtime.wake.set()
        return {"ok": True, "ev": {"target_soc": clean["target_soc"], "ready_by": clean["ready_by"]}}

    # ------------------------------------------------------------- EOSdash

    @app.api_route("/expert/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    async def expert(path: str, request: Request) -> Response:
        """EOSdash, the full EOS interface, under our ingress path."""
        # Header names arrive lower-case. Keep that spelling, otherwise EOSdash gets
        # the ingress path twice and builds its links from the wrong one.
        headers = {k.lower(): v for k, v in request.headers.items()
                   if k.lower() not in HOP_HEADERS}
        headers["x-ingress-path"] = request.headers.get("x-ingress-path", "") + "/expert"
        try:
            upstream = await dash.request(
                request.method, "/" + path, params=request.query_params,
                content=await request.body(), headers=headers,
            )
        except httpx.HTTPError as err:
            raise HTTPException(502, f"EOSdash not reachable: {err or type(err).__name__}") from err
        return Response(
            upstream.content, upstream.status_code,
            {k: v for k, v in upstream.headers.items() if k.lower() not in HOP_HEADERS},
        )

    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    return app
