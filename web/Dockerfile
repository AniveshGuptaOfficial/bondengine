# syntax=docker/dockerfile:1

FROM node:18-alpine AS frontend

WORKDIR /frontend

COPY web/frontend/package.json web/frontend/package-lock.json ./
RUN npm ci

COPY web/frontend/ ./
RUN npm run build


FROM python:3.12.10-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    BONDENGINE_STATIC_DIR=/app/web/frontend/dist

WORKDIR /app

RUN useradd --create-home --uid 10001 bondengine

COPY web/backend/requirements.txt ./web/backend/requirements.txt
RUN python -m pip install --no-cache-dir -r web/backend/requirements.txt

COPY --chown=bondengine:bondengine src ./src
COPY --chown=bondengine:bondengine web ./web
COPY --chown=bondengine:bondengine --from=frontend /frontend/dist ./web/frontend/dist

USER bondengine
EXPOSE 8000

CMD ["sh", "-c", "exec python -m uvicorn web.backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
