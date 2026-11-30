# syntax=docker/dockerfile:1@sha256:4edf897a3ffa55b89f906fc8cc78afdb3f1834cc9c7083565e611a8a7d5fe99e
# Базовый образ закреплён по digest (неизменяемая ссылка); тег оставлен для читаемости.
ARG PYTHON_IMAGE=python:3.12-alpine@sha256:e064671ca452259bab50e8e2c7bd896e39e9a343bb06ca25234adf6fe18d0fc7

# Стадия сборки: зависимости устанавливаются отдельно от исходного кода.
FROM ${PYTHON_IMAGE} AS build
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore
WORKDIR /build
# Файл зависимостей копируется до исходников: слой установки берётся из кэша,
# пока requirements.txt не изменился.
COPY requirements.txt .
RUN pip install --prefix=/install -r requirements.txt

# Финальная стадия: интерпретатор, установленные пакеты и код сервиса.
FROM ${PYTHON_IMAGE}
# Версия приложения задаётся при сборке и возвращается в ответах сервиса.
ARG APP_VERSION=0.1.0
LABEL org.bstu.student.id="230246" \
      org.bstu.variant="26" \
      org.bstu.course="RSIOT" \
      org.bstu.slug="230246-v26" \
      org.opencontainers.image.version="${APP_VERSION}"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8106 \
    APP_VERSION=${APP_VERSION}
WORKDIR /srv
# pip в рабочем образе не нужен.
RUN python -m pip uninstall -y pip
COPY --from=build /install /usr/local
COPY telemetry ./telemetry
USER 10001:10001
EXPOSE 8106
# Exec-форма: процесс становится PID 1 и получает SIGTERM напрямую.
CMD ["python", "-m", "telemetry"]
