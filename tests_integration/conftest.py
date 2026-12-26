"""The integration against the real add-on app, which talks to stand-ins for EOS and evcc."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "ha_eos" / "app"))  # the add-on's package
sys.path.insert(0, str(ROOT / "ha_eos"))          # custom_components
sys.path.insert(0, str(ROOT))

from tests.conftest import _serve, _start, make_settings  # noqa: E402, F401
from tests.test_api import STEPS  # noqa: E402


@pytest.fixture(scope="session")
def servers():
    """Home Assistant's test setup blocks sockets; the stand-ins need them."""
    import pytest_socket

    from tests import fake_eos, fake_evcc, fake_ha

    pytest_socket.enable_socket()
    return {"eos": _serve(fake_eos.app), "ha": _serve(fake_ha.app), "evcc": _serve(fake_evcc.app)}


@pytest.fixture(autouse=True)
def _integration(socket_enabled, enable_custom_integrations):
    yield


@pytest.fixture
def addon(make_settings):  # noqa: F811
    """A running add-on, set up with battery and car. Returns helpers to drive it."""
    import httpx

    from ha_eos.server import create_app

    settings = make_settings()
    # the add-on ships exactly the integration under test
    (settings.integration_src / "manifest.json").write_text(
        (ROOT / "ha_eos" / "custom_components" / "ha_eos" / "manifest.json").read_text("utf-8"), "utf-8")
    app = create_app(settings)
    url, stop = _start(app)

    class Addon:
        def __init__(self) -> None:
            self.url, self.app, self.runtime = url, app, app.state.runtime
            self.http = httpx.Client(base_url=url, timeout=20)

        def post(self, path, body=None):
            return self.http.post(path, json=body or {})

        def set_up(self, **extra):
            for step, values in {**STEPS, **extra}.items():
                answer = self.post(f"/api/step/{step}", {"values": values})
                assert answer.status_code == 200, (step, answer.text)
            assert self.post("/api/finish").status_code == 200
            assert self.post("/api/integration/install").json()["ok"]
            self.token = app.state.runtime_token()

    running = Addon()
    yield running
    running.http.close()
    stop()  # Home Assistant's test setup accepts no threads left behind
