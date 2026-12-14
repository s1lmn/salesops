FROM python:3.12-slim-bookworm AS backend
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* && useradd -r -u 10001 -s /usr/sbin/nologin lab
COPY requirements.txt ./
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY salesops ./salesops
USER lab
CMD ["python","-m","uvicorn","salesops.app:create_app","--factory","--host","0.0.0.0","--port","8000","--no-access-log"]

FROM node:24-bookworm-slim AS web
WORKDIR /srv
ENV NEXT_TELEMETRY_DISABLED=1 COMPOSE_API=1
COPY web/package*.json ./
RUN npm ci --no-fund --no-audit
COPY web ./
RUN npm run build && chown -R node:node .next
ENV NODE_ENV=production
USER node
CMD ["node","node_modules/next/dist/bin/next","start","-H","0.0.0.0","-p","3722"]
