FROM node:24-bookworm-slim AS ui
WORKDIR /app/web
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /app
ENV MALLOC_ARENA_MAX=2 MALLOC_TRIM_THRESHOLD_=262144 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH" DATA_DIR=/data/state PORT=3000
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core ca-certificates tzdata \
    && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir uv==0.13.9
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache --no-install-project --no-python-downloads
COPY --from=ui /app/web/dist /app/web/dist
COPY --from=ui /app/web/node_modules/@fontsource-variable /app/web/node_modules/@fontsource-variable
COPY --chown=1000:1000 web/public/art /app/web/public/art
COPY --chown=1000:1000 ops /app/ops
COPY --chown=1000:1000 tablecall /app/tablecall
COPY --chown=1000:1000 studio /app/studio
RUN mkdir -p /data && chown 1000:1000 /data && chmod -R a+rX /app/web/dist /app/web/node_modules
USER 1000:1000
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/health',timeout=4).read()"
CMD ["python", "-m", "ops.service"]
