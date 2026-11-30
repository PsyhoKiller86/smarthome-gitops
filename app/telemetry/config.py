"""Конфигурация сервиса: значения читаются только из переменных окружения."""
from __future__ import annotations

import os
import socket
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    port: int
    stu_id: str
    stu_variant: str
    version: str
    pod_name: str
    pod_namespace: str
    alert_threshold_c: float
    log_level: str
    warmup_seconds: float
    db_password_present: bool

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ
        return cls(
            port=int(env.get("PORT", "8106")),
            stu_id=env.get("STU_ID", "unknown"),
            stu_variant=env.get("STU_VARIANT", "unknown"),
            version=env.get("APP_VERSION", "dev"),
            pod_name=env.get("POD_NAME") or socket.gethostname(),
            pod_namespace=env.get("POD_NAMESPACE", "-"),
            alert_threshold_c=float(env.get("ALERT_THRESHOLD_C", "30")),
            log_level=env.get("LOG_LEVEL", "INFO").upper(),
            warmup_seconds=float(env.get("WARMUP_SECONDS", "3")),
            # Значение секрета нигде не выводится: фиксируется только факт его наличия.
            db_password_present=bool(env.get("DB_PASSWORD")),
        )
