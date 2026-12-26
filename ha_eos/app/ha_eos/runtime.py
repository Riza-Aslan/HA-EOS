"""What the running add-on knows and does not need to keep across restarts."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class ControlState:
    """What the control loop last decided for the home battery."""

    route: str = "none"
    stage: str = "off"
    action: str = "normal"       # what is (or would be) set: normal, hold, charge, discharge
    mode: str | None = None      # the EOS operation mode behind it
    reason: str | None = None    # why not the plan: "no_plan", "stale"
    since: datetime | None = None
    applied: bool | None = None  # None: nothing was sent (off, dry run, or not our job)
    error: str | None = None
    holding: bool = False        # evcc is currently under our external control
    log: deque[dict[str, Any]] = field(default_factory=lambda: deque(maxlen=30))


@dataclass
class Runtime:
    plan: dict[str, Any] | None = None
    solution: dict[str, Any] | None = None
    plan_at: datetime | None = None          # end of the last successful run
    currency: str | None = None
    last_values: dict[str, float] = field(default_factory=dict)   # last value sent per key
    zero_rounds: dict[str, int] = field(default_factory=dict)     # see bridge.plausible
    integration_seen: datetime | None = None
    integration_version: str | None = None
    control: ControlState = field(default_factory=ControlState)
    run_lock: asyncio.Lock = field(default_factory=asyncio.Lock)      # one planning run at a time
    config_lock: asyncio.Lock = field(default_factory=asyncio.Lock)   # answers and EOS config together
    wake: asyncio.Event = field(default_factory=asyncio.Event)    # "plan now"
