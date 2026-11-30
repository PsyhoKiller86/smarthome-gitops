"""Точка входа: python -m telemetry. Порт задаётся переменной PORT."""
from __future__ import annotations

import contextlib
import signal
import threading

import uvicorn

from .config import Settings
from .logging_config import LOGGING_CONFIG


class Server(uvicorn.Server):
    """Сервер, завершающийся с кодом 0 после SIGTERM/SIGINT.

    Штатная реализация после корректной остановки повторно поднимает полученный
    сигнал, из-за чего процесс завершается с кодом 143 (128 + 15).
    """

    @contextlib.contextmanager
    def capture_signals(self):
        if threading.current_thread() is not threading.main_thread():
            yield
            return
        original = {sig: signal.signal(sig, self.handle_exit) for sig in (signal.SIGINT, signal.SIGTERM)}
        try:
            yield
        finally:
            for sig, handler in original.items():
                signal.signal(sig, handler)


def main() -> None:
    settings = Settings.from_env()
    config = uvicorn.Config(
        "telemetry.main:app",
        host="0.0.0.0",
        port=settings.port,
        log_config=LOGGING_CONFIG,
        access_log=False,
        timeout_graceful_shutdown=10,
    )
    Server(config).run()


if __name__ == "__main__":
    main()
