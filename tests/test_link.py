import asyncio
import json

import pytest

from ha_eos.link import MARKER, Link, LinkError
from ha_eos.runtime import Runtime
from ha_eos.store import Store
from tests import fake_ha


@pytest.fixture
def link(make_settings):
    settings = make_settings(addon=True)
    store = Store(settings.data_dir / "state.json")
    return Link(settings, store, Runtime()), settings, store


def test_install_copies_and_marks(link):
    link, settings, store = link
    assert link.status()["step"] == "install" and link.status()["possible"]
    link.install()
    target = settings.ha_config_dir / "custom_components" / "ha_eos"
    assert json.loads((target / "manifest.json").read_text())["version"] == "9.9.9"
    assert (target / MARKER).exists() and store.load()["integration"]["enabled"]
    assert link.status()["step"] == "restart"  # Home Assistant loads integrations at start only
    link.mark_restarted()
    assert link.status()["step"] == "confirm"
    link.seen("9.9.9")
    assert link.status()["step"] == "connected" and not link.update_pending()


def test_a_copy_from_someone_else_is_left_alone(link):
    link, settings, _ = link
    target = settings.ha_config_dir / "custom_components" / "ha_eos"
    target.mkdir(parents=True)
    (target / "manifest.json").write_text('{"version": "0.0.1"}')
    assert link.status()["foreign"]
    with pytest.raises(LinkError, match="foreign"):
        link.install()
    with pytest.raises(LinkError, match="foreign"):
        link.remove()
    assert json.loads((target / "manifest.json").read_text())["version"] == "0.0.1"
    link.install(force=True)
    assert not link.status()["foreign"] and link.status()["installed"] == "9.9.9"


def test_add_on_update_brings_the_integration_along(link):
    link, settings, _ = link
    assert link.update_if_managed() is False  # never installed: nothing is copied uninvited
    link.install()
    link.mark_restarted()
    link.seen("9.9.9")
    (settings.integration_src / "manifest.json").write_text('{"version": "10.0.0"}')
    assert link.update_if_managed() is True
    assert link.status()["installed"] == "10.0.0"
    link.seen("9.9.9")  # Home Assistant still runs the old copy
    assert link.status()["step"] == "restart" and link.update_pending()
    assert link.update_if_managed() is False  # already current


def test_remove(link):
    link, settings, store = link
    link.install()
    link.remove()
    assert not (settings.ha_config_dir / "custom_components" / "ha_eos").exists()
    assert not store.load()["integration"]["enabled"] and link.status()["step"] == "install"


def test_missing_bundle_or_folder(make_settings, tmp_path):
    settings = make_settings(integration_src=tmp_path / "nothing")
    link = Link(settings, Store(settings.data_dir / "state.json"), Runtime())
    assert not link.status()["possible"]
    with pytest.raises(LinkError, match="no_bundle"):
        link.install()
    settings = make_settings(ha_config_dir=tmp_path / "not-mapped")
    link = Link(settings, Store(settings.data_dir / "state.json"), Runtime())
    with pytest.raises(LinkError, match="no_config_dir"):
        link.install()


def test_token_is_stable_and_checked(link):
    link, _, _ = link
    assert not link.allows("Bearer anything")  # no token yet: nobody gets in
    token = link.token()
    assert link.token() == token and len(token) > 30
    assert link.allows(f"Bearer {token}") and not link.allows("Bearer wrong")
    assert not link.allows(None) and not link.allows("")


def test_announce_only_when_wanted(link):
    link, _, store = link
    assert asyncio.run(link.announce()) is False and fake_ha.DISCOVERY == []
    link.install()
    assert asyncio.run(link.announce()) is True
    message = fake_ha.DISCOVERY[0]
    assert message["service"] == "ha_eos" and message["config"]["token"] == link.token()
    assert message["config"]["port"] == 8099 and message["config"]["host"]
    assert store.load()["integration"]["discovery"]
    asyncio.run(link.withdraw())
    assert fake_ha.DISCOVERY == [] and store.load()["integration"]["discovery"] is None
