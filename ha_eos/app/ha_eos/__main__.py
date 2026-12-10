"""Container entry point: start EOS, then the assistant."""

from __future__ import annotations

import logging
import os
import signal
import subprocess
import sys
import threading

import uvicorn

from .server import create_app
from .settings import Settings

EOS_COMMAND = [sys.executable, "-m", "akkudoktoreos.server.eos", "--host", "0.0.0.0",
               "--run_as_user", "eos"]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    settings = Settings.from_env()
    eos: subprocess.Popen | None = None
    if settings.start_eos:
        eos = subprocess.Popen(EOS_COMMAND)

        def stop_when_eos_exits() -> None:
            code = eos.wait()
            logging.error("EOS exited with code %s, stopping so the add-on gets restarted", code)
            os.kill(os.getpid(), signal.SIGTERM)

        threading.Thread(target=stop_when_eos_exits, daemon=True).start()
    try:
        uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")
    finally:
        if eos and eos.poll() is None:
            eos.terminate()
            try:
                eos.wait(timeout=20)
            except subprocess.TimeoutExpired:
                eos.kill()


if __name__ == "__main__":
    main()
