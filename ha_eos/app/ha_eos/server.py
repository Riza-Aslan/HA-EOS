"""Web server of the add-on: assistant API, static UI, proxy to EOSdash."""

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

from . import __version__, bridge, entities, eos_config, parse, units, wizard
from .eos_api import EosApi, EosError
from .ha import HaApi, HaError, energy_suggestions
from .settings import Settings
from .store import Store

HERE = Path(__file__).parent
INGRESS_PEERS = {"172.30.32.2", "127.0.0.1"}  # Supervisor ingress proxy, local health check
LANGUAGES = ("de", "en")
HOP_HEADERS = {
    "connection", "content-encoding", "content-length", "host", "keep-alive",
    "transfer-encoding", "upgrade", "accept-encoding",
}


def create_app(settings: Settings) -> FastAPI:
    eos = EosApi(settings.eos_url)
    ha = HaApi(settings.ha_url, settings.ha_ws_url, settings.ha_token)
    store = Store(settings.data_dir / "state.json")
    dash = httpx.AsyncClient(base_url=settings.eosdash_url, timeout=60)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        task = asyncio.create_task(bridge.run_forever(ha, eos, store, settings.bridge_interval))
        yield
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await asyncio.gather(eos.close(), ha.close(), dash.aclose())

    app = FastAPI(title="HA-EOS", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def only_ingress(request: Request, call_next):
        # Inside Home Assistant the UI has no login of its own: Home Assistant
        # authenticates the user and forwards through the ingress proxy only.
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
        eos_info: dict[str, Any] = {"ok": False}
        try:
            eos_info = {"ok": True, **(await eos.health())}
        except EosError as err:
            eos_info["error"] = str(err)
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
        except HaError as err:
            ha_info["error"] = str(err)
        return {
            "version": __version__,
            "steps": wizard.progress(data),
            "answers": data["answers"],
            "missing": wizard.missing_required(data),
            "last_run": data["last_run"],
            "eos": eos_info,
            "ha": ha_info,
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
        if errors:
            return JSONResponse({"ok": False, "errors": errors}, 422)

        data["answers"][step_id] = clean
        data["done"] = [s for s in data["done"] if s != step_id]
        data["skipped"] = [s for s in data["skipped"] if s != step_id]
        store.save(data)  # keep the input even if EOS is down
        try:
            for path, value in eos_config.writes_for_step(step_id, data["answers"]):
                try:
                    await eos.put_config(path, value)
                except EosError as err:
                    raise EosError(f"{path}: {err}") from err
        except EosError as err:
            return JSONResponse({"ok": False, "eos_error": str(err)}, 502)
        data["done"].append(step_id)
        store.save(data)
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

    def summary(plan: dict | None, solution: dict | None) -> dict[str, Any]:
        rows = parse.series_rows(solution)
        total = lambda key: round(sum(r[key] or 0 for r in rows), 2)  # noqa: E731
        devices = parse.actuator_states(plan, datetime.now(timezone.utc))
        return {
            "rows": rows,
            "totals": {
                "pv_kwh": round(total("pv_wh") / 1000, 1),
                "load_kwh": round(total("load_wh") / 1000, 1),
                "grid_import_kwh": round(total("grid_import_wh") / 1000, 1),
                "grid_export_kwh": round(total("grid_export_wh") / 1000, 1),
                "costs": total("costs_amt"),
                "revenue": total("revenue_amt"),
            },
            "devices": [
                {
                    "id": actuator,
                    "mode": ((slot["current"] or {}).get("operation_mode_id") or "").lower(),
                    "factor": (slot["current"] or {}).get("operation_mode_factor"),
                    "next_mode": ((slot["next"] or {}).get("operation_mode_id") or "").lower(),
                    "next_change": (slot["next"] or {}).get("execution_time"),
                }
                for actuator, slot in devices.items()
            ],
            "valid_until": (plan or {}).get("valid_until"),
        }

    @app.get("/api/plan")
    async def plan() -> Any:
        try:
            return summary(await eos.plan(), await eos.solution())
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
            if ha.configured:
                measurements = await bridge.push_measurements(ha, eos, data["answers"])
            # Outside the add-on EOS starts with planning disabled; make sure it
            # keeps replanning on its own after this first run.
            await eos.put_config("ems/mode", "OPTIMIZATION")
            await eos.run()
            result = summary(await eos.plan(), await eos.solution())
            if ha.configured:
                await bridge.publish_plan(ha, eos)
        except (EosError, HaError) as err:
            data["last_run"] = {"ok": False, "at": datetime.now(timezone.utc).isoformat(),
                                "error": str(err)}
            store.save(data)
            return JSONResponse({"ok": False, "error": str(err),
                                 "measurements": measurements}, 502)
        data["last_run"] = {"ok": True, "at": datetime.now(timezone.utc).isoformat()}
        store.save(data)
        return {"ok": True, "measurements": measurements, **result}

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
