# syntax=docker/dockerfile:1
# Imágenes oficiales multi-arquitectura (linux/arm64 en la Raspberry Pi y linux/amd64 en un PC).

FROM node:22-bookworm-slim AS webbuild
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html vite.config.ts tsconfig.json tsconfig.app.json tsconfig.node.json ./
COPY public ./public
COPY src ./src
RUN npm run build

FROM nginx:1.27-alpine AS web
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=webbuild /src/dist /usr/share/nginx/html

FROM python:3.12-slim-bookworm AS api
WORKDIR /app
RUN useradd --create-home --uid 1000 --shell /bin/bash app \
    && apt-get update \
    && apt-get install -y --no-install-recommends util-linux \
    && rm -rf /var/lib/apt/lists/*
COPY api/requirements.txt /tmp/api-requirements.txt
COPY fetch/requirements.txt /tmp/fetch-requirements.txt
RUN pip install --no-cache-dir -r /tmp/api-requirements.txt -r /tmp/fetch-requirements.txt
COPY api /app/api
COPY fetch /app/fetch
COPY deploy/entrypoint.sh /entrypoint.sh
COPY --from=webbuild /src/dist /app/dist
RUN chmod +x /entrypoint.sh \
    && mkdir -p /data \
    && chown -R app:app /app /data
ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    DATABASE_PATH=/data/endurance.db \
    DATA_DIR=/data \
    GARMIN_TOKEN_DIR=/data/garmin \
    TZ=Europe/Madrid
VOLUME ["/data"]
EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
CMD ["uvicorn", "api.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
