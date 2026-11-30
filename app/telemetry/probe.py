"""Клиент для проверки доступности сервиса во время обновления: python -m telemetry.probe.

Выполняет запросы к URL в течение заданного времени и выводит сводку: число успешных
и неуспешных ответов, распределение по версиям приложения. Используется как проверка
нулевого простоя при RollingUpdate и как источник нагрузки для HorizontalPodAutoscaler.
"""
from __future__ import annotations

import argparse
import threading
import time
import urllib.error
import urllib.request
from collections import Counter


def run(url: str, duration: float, interval: float, threads: int, timeout: float) -> dict:
    lock = threading.Lock()
    statuses: Counter = Counter()
    versions: Counter = Counter()
    failures: list[str] = []
    deadline = time.monotonic() + duration

    def worker() -> None:
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(url, timeout=timeout) as resp:
                    code = resp.status
                    version = resp.headers.get("X-App-Version", "-")
            except urllib.error.HTTPError as exc:
                code, version = exc.code, "-"
            except Exception as exc:  # сетевые сбои фиксируются как ошибки запроса
                code, version = "error", "-"
                with lock:
                    if len(failures) < 10:
                        failures.append(f"{time.strftime('%H:%M:%S')} {type(exc).__name__}: {exc}")
            with lock:
                statuses[str(code)] += 1
                if version != "-":
                    versions[version] += 1
            if interval:
                time.sleep(interval)

    pool = [threading.Thread(target=worker) for _ in range(threads)]
    for t in pool:
        t.start()
    for t in pool:
        t.join()
    total = sum(statuses.values())
    ok = statuses.get("200", 0)
    return {"total": total, "ok": ok, "failed": total - ok, "statuses": dict(statuses), "versions": dict(versions), "errors": failures}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--duration", type=float, default=60.0, help="длительность, с")
    parser.add_argument("--interval", type=float, default=0.1, help="пауза между запросами одного потока, с")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=2.0, help="тайм-аут одного запроса, с")
    args = parser.parse_args()
    print(f"probe start: url={args.url} duration={args.duration:g}s threads={args.threads}", flush=True)
    result = run(args.url, args.duration, args.interval, args.threads, args.timeout)
    print(f"probe result: total={result['total']} ok={result['ok']} failed={result['failed']}", flush=True)
    print(f"probe statuses: {result['statuses']}", flush=True)
    print(f"probe versions: {result['versions']}", flush=True)
    for line in result["errors"]:
        print(f"probe error: {line}", flush=True)


if __name__ == "__main__":
    main()
