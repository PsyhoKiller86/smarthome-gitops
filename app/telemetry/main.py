"""HTTP-интерфейс сервиса телеметрии: оценка показаний датчиков, проверки живости и готовности."""
from __future__ import annotations

import asyncio
import logging
import math
import time
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Query, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from .config import Settings

log = logging.getLogger("telemetry")

# Превышение порога на эту величину и более считается критическим.
CRITICAL_MARGIN_C = 10.0

# Рекомендация оператору для каждого уровня severity.
RECOMMENDATIONS = {
    "ok": "действий не требуется",
    "warning": "проверить вентиляцию помещения",
    "critical": "отключить нагреватель и проверить помещение",
}


class Reading(BaseModel):
    sensor_id: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,64}$", description="Идентификатор датчика")
    temperature_c: float = Field(ge=-80, le=200, description="Температура, °C")
    humidity_pct: Optional[float] = Field(default=None, ge=0, le=100, description="Влажность, %")


class Metrics:
    """Счётчики процесса для эндпоинта /metrics (формат текстовой экспозиции Prometheus)."""

    def __init__(self) -> None:
        self.requests: dict[tuple[str, int], int] = {}
        self.evaluated = 0
        self.alerts = 0

    def observe(self, method: str, status: int) -> None:
        key = (method, status)
        self.requests[key] = self.requests.get(key, 0) + 1


async def _become_ready(app: FastAPI, delay: float) -> None:
    """Имитация прогрева: проба готовности возвращает 503 до истечения паузы."""
    await asyncio.sleep(delay)
    app.state.ready = True
    log.info("readiness reached after %.1f s warm-up", delay)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings.from_env()
    app.state.settings = settings
    app.state.metrics = Metrics()
    app.state.ready = False
    log.info(
        "service start: STU_ID=%s STU_VARIANT=%s version=%s port=%d pod=%s namespace=%s",
        settings.stu_id, settings.stu_variant, settings.version, settings.port,
        settings.pod_name, settings.pod_namespace,
        extra={"stu_id": settings.stu_id, "stu_variant": settings.stu_variant},
    )
    log.info("config from ConfigMap: ALERT_THRESHOLD_C=%g LOG_LEVEL=%s", settings.alert_threshold_c, settings.log_level)
    log.info("secret from Secret: DB_PASSWORD present=%s (value is not logged)", str(settings.db_password_present).lower())
    warmup = asyncio.create_task(_become_ready(app, settings.warmup_seconds))
    yield
    # Готовность снимается при остановке; окно для снятия адреса с Service обеспечивает пауза preStop.
    app.state.ready = False
    log.info("shutdown started: readiness withdrawn, draining in-flight requests")
    warmup.cancel()
    log.info("graceful shutdown complete")


app = FastAPI(title="SmartHome telemetry", version="0.3.0", lifespan=lifespan)

QUIET_PATHS = ("/health/live", "/health/ready", "/metrics")


@app.middleware("http")
async def access_log(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    settings: Settings = app.state.settings
    path = request.url.path
    response.headers["X-App-Version"] = settings.version
    response.headers["X-Served-By"] = settings.pod_name
    app.state.metrics.observe(request.method, response.status_code)
    if path in QUIET_PATHS and response.status_code < 400:
        level = logging.DEBUG  # периодические пробы не засоряют журнал
    elif response.status_code >= 500:
        level = logging.WARNING
    else:
        level = logging.INFO
    log.log(
        level,
        "%s %s -> %d",
        request.method, path, response.status_code,
        extra={"method": request.method, "path": path, "status": response.status_code, "duration_ms": elapsed_ms},
    )
    return response


@app.get("/health/live")
async def live():
    """Живость: проверяется только сам процесс, внешние зависимости не опрашиваются."""
    return {"status": "alive"}


@app.get("/health/ready")
async def ready():
    """Готовность принимать трафик: 503 во время прогрева и после начала остановки."""
    if not app.state.ready:
        return JSONResponse(status_code=503, content={"status": "warming up"})
    return {"status": "ready"}


@app.get("/")
async def info():
    """Сведения о экземпляре: версия, под, метаданные студента, значения из ConfigMap и Secret."""
    s: Settings = app.state.settings
    return {
        "service": "smarthome-telemetry",
        "release": "excess-value",
        "version": s.version,
        "pod": s.pod_name,
        "namespace": s.pod_namespace,
        "stu_id": s.stu_id,
        "stu_variant": s.stu_variant,
        "alert_threshold_c": s.alert_threshold_c,
        "secret_configured": s.db_password_present,
    }


@app.post("/readings/evaluate")
async def evaluate(reading: Reading):
    """Сравнивает показание с порогом ALERT_THRESHOLD_C; результат нигде не сохраняется."""
    s: Settings = app.state.settings
    m: Metrics = app.state.metrics
    excess = reading.temperature_c - s.alert_threshold_c
    if excess >= CRITICAL_MARGIN_C:
        severity = "critical"
    elif excess > 0:
        severity = "warning"
    else:
        severity = "ok"
    m.evaluated += 1
    if severity != "ok":
        m.alerts += 1
    return {
        "sensor_id": reading.sensor_id,
        "temperature_c": reading.temperature_c,
        "threshold_c": s.alert_threshold_c,
        "exceeded": excess > 0,
        "excess_c": round(max(excess, 0.0), 1),
        "severity": severity,
        "recommendation": RECOMMENDATIONS[severity],
        "version": s.version,
        "pod": s.pod_name,
    }


@app.get("/analyze")
def analyze(samples: int = Query(100_000, ge=1, le=2_000_000), window: int = Query(50, ge=1, le=1000)):
    """Вычислительно ёмкий разбор синтетического ряда: скользящее среднее и максимум.

    Обработчик синхронный и выполняется в пуле потоков; эндпоинт служит источником нагрузки
    на процессор для эксперимента с HorizontalPodAutoscaler.
    """
    total = 0.0
    peak = float("-inf")
    buf = [0.0] * window
    acc = 0.0
    for i in range(samples):
        value = 22.0 + 6.0 * math.sin(i / 97.0) + 1.5 * math.sin(i / 13.0)
        acc += value - buf[i % window]
        buf[i % window] = value
        avg = acc / min(i + 1, window)
        total += avg
        if avg > peak:
            peak = avg
    s: Settings = app.state.settings
    return {"samples": samples, "window": window, "mean_of_averages": round(total / samples, 4), "peak": round(peak, 4), "pod": s.pod_name}


@app.get("/metrics", response_class=PlainTextResponse)
async def metrics() -> Response:
    m: Metrics = app.state.metrics
    s: Settings = app.state.settings
    lines = [
        "# HELP smarthome_readings_evaluated_total Readings evaluated since process start.",
        "# TYPE smarthome_readings_evaluated_total counter",
        f"smarthome_readings_evaluated_total {m.evaluated}",
        "# HELP smarthome_threshold_alerts_total Readings above the threshold since process start.",
        "# TYPE smarthome_threshold_alerts_total counter",
        f"smarthome_threshold_alerts_total {m.alerts}",
        "# HELP smarthome_ready Readiness of the instance (1 ready, 0 not).",
        "# TYPE smarthome_ready gauge",
        f"smarthome_ready {int(app.state.ready)}",
        "# HELP smarthome_build_info Build information.",
        "# TYPE smarthome_build_info gauge",
        f'smarthome_build_info{{version="{s.version}"}} 1',
        "# HELP smarthome_http_requests_total HTTP requests by method and status.",
        "# TYPE smarthome_http_requests_total counter",
    ]
    for (method, status), count in sorted(m.requests.items()):
        lines.append(f'smarthome_http_requests_total{{method="{method}",status="{status}"}} {count}')
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
