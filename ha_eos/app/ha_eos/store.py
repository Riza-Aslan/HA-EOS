"""The assistant's own state: wizard answers and progress, one JSON file."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

EMPTY: dict[str, Any] = {"answers": {}, "done": [], "skipped": [], "last_run": None,
                         "finished": None,
                         # the Home Assistant integration: wanted by the user? its access token
                         "integration": {"enabled": False, "token": None, "discovery": None}}


class Store:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> dict[str, Any]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        merged = {**json.loads(json.dumps(EMPTY)), **(data if isinstance(data, dict) else {})}
        if merged["finished"] is None:  # files written before 0.2.0
            merged["finished"] = bool((merged["last_run"] or {}).get("ok"))
        return merged

    def save(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self._path)
