import socket
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn

sys.path.insert(0, str(Path(__file__).parent.parent / "ha_eos" / "app"))


def _start(app):
    """Run an ASGI app on a free local port. Returns its address and a function to stop it."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    def stop() -> None:
        server.should_exit = True
        thread.join(10)

    for _ in range(200):
        if server.started:
            return f"http://127.0.0.1:{port}", stop
        time.sleep(0.02)
    raise RuntimeError("test server did not start")


def _serve(app) -> str:
    """The same, for the whole test session."""
    return _start(app)[0]


@pytest.fixture(scope="session")
def servers():
    from tests import fake_eos, fake_evcc, fake_ha

    return {"eos": _serve(fake_eos.app), "ha": _serve(fake_ha.app), "evcc": _serve(fake_evcc.app)}


@pytest.fixture
def make_settings(servers, tmp_path):
    """Settings that point the add-on at the stand-ins."""
    from ha_eos.settings import Settings
    from tests import fake_eos, fake_evcc, fake_ha

    fake_eos.reset()
    fake_evcc.reset()
    fake_ha.SERVICE_CALLS.clear()
    fake_ha.DISCOVERY.clear()
    for entity_id in [e for e in fake_ha.STATES if e.startswith("sensor.ha_eos_")]:
        del fake_ha.STATES[entity_id]
    bundle = tmp_path / "bundle" / "ha_eos"
    bundle.mkdir(parents=True)
    (bundle / "manifest.json").write_text('{"domain": "ha_eos", "version": "9.9.9"}', "utf-8")
    (bundle / "__init__.py").write_text("", "utf-8")
    (tmp_path / "config").mkdir()

    def build(**changes):
        values = dict(
            addon=False, host="127.0.0.1", port=8099, eos_url=servers["eos"],
            eosdash_url="http://127.0.0.1:9", ha_url=servers["ha"] + "/api",
            ha_ws_url=servers["ha"].replace("http", "ws") + "/api/websocket", ha_token="test",
            data_dir=tmp_path / "data", start_eos=False,
            # Long intervals: the tests drive the rounds themselves.
            bridge_interval=3600, control_interval=3600,
            supervisor_url=servers["ha"], supervisor_token="supervisor",
            ha_config_dir=tmp_path / "config", integration_src=bundle,
        )
        values.update(changes)
        return Settings(**values)

    return build
