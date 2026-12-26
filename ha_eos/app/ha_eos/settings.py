"""Runtime settings, read once from the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    addon: bool  # True when started by the Home Assistant Supervisor
    host: str
    port: int
    eos_url: str
    eosdash_url: str
    ha_url: str
    ha_ws_url: str
    ha_token: str
    data_dir: Path
    start_eos: bool
    bridge_interval: int
    control_interval: int
    supervisor_url: str
    supervisor_token: str
    ha_config_dir: Path
    integration_src: Path

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ
        addon = "SUPERVISOR_TOKEN" in env
        return cls(
            addon=addon,
            # Inside the add-on the ingress proxy reaches us over the Docker network and
            # the server only answers that proxy. Standalone there is no such gate, so
            # stay on loopback unless told otherwise.
            host=env.get("HA_EOS_HOST", "0.0.0.0" if addon else "127.0.0.1"),
            port=int(env.get("HA_EOS_PORT", "8099")),
            eos_url=env.get("HA_EOS_EOS_URL", "http://127.0.0.1:8503").rstrip("/"),
            eosdash_url=env.get("HA_EOS_EOSDASH_URL", "http://127.0.0.1:8504").rstrip("/"),
            ha_url=env.get("HA_EOS_HA_URL", "http://supervisor/core/api").rstrip("/"),
            ha_ws_url=env.get("HA_EOS_HA_WS_URL", "ws://supervisor/core/websocket"),
            ha_token=env.get("SUPERVISOR_TOKEN") or env.get("HA_EOS_HA_TOKEN", ""),
            data_dir=Path(env.get("HA_EOS_DATA_DIR", "/data/ha_eos")),
            start_eos=env.get("HA_EOS_START_EOS", "1") != "0",
            bridge_interval=int(env.get("HA_EOS_BRIDGE_INTERVAL", "300")),
            control_interval=int(env.get("HA_EOS_CONTROL_INTERVAL", "30")),
            supervisor_url=env.get("HA_EOS_SUPERVISOR_URL", "http://supervisor").rstrip("/"),
            supervisor_token=env.get("SUPERVISOR_TOKEN", ""),
            # The Home Assistant configuration folder, mapped into the add-on. The
            # integration is copied to custom_components/ in there, on request only.
            ha_config_dir=Path(env.get("HA_EOS_HA_CONFIG_DIR", "/homeassistant")),
            integration_src=Path(env.get("HA_EOS_INTEGRATION_SRC",
                                         "/opt/ha_eos_integration/ha_eos")),
        )
