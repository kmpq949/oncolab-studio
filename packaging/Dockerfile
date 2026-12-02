# Hardened non-root enterprise container for OncoLab Studio v1.0.0 (Research Use Only)
FROM node:22-slim AS frontend-builder
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ONCOLAB_DATA_DIR=/data \
    ONCOLAB_HOST=127.0.0.1 \
    ONCOLAB_PORT=8765

RUN groupadd --gid 10001 oncolab && \
    useradd --uid 10001 --gid 10001 --create-home --shell /bin/bash oncolab && \
    mkdir -p /app /data && chown -R oncolab:oncolab /app /data

WORKDIR /app
COPY packaging/requirements-locked.txt ./
RUN pip install --no-cache-dir -r requirements-locked.txt

COPY backend/ ./backend/
COPY examples/ ./examples/
COPY shared/ ./shared/
COPY scripts/ ./scripts/
COPY --from=frontend-builder /build/frontend/dist ./frontend/dist
RUN chown -R oncolab:oncolab /app

USER oncolab
VOLUME ["/data"]
EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=3)"

CMD ["uvicorn", "backend.api.app:app", "--host", "127.0.0.1", "--port", "8765"]
