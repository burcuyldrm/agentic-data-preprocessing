# syntax=docker/dockerfile:1
# FastAPI backend imajı. Derleme bağlamı: depo kökü.

FROM python:3.12-slim AS builder
WORKDIR /build
COPY requirements.txt .
RUN python -m venv --without-pip /opt/venv \
    && pip --python /opt/venv/bin/python install --no-cache-dir --no-compile -r requirements.txt \
    # Kütüphanelerin kendi test paketleri çalışma anında kullanılmaz (imaj boyutu)
    && for p in numpy scipy pandas sklearn pyarrow; do \
         find "/opt/venv/lib/python3.12/site-packages/$p" -type d -name tests -prune -exec rm -rf {} + ; \
       done

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    DB_PATH=/data/db/agentic_preprocessing.db \
    UPLOAD_DIR=/data/datasets/uploads \
    RESEARCH_STORAGE_DIR=/data/datasets/research

RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin app \
    && install -d -o app -g app /data /data/db /data/datasets

COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY src ./src
# Şema çalışma anında src/persistence/db.py tarafından okunur
COPY docs/database/schema.sql ./docs/database/schema.sql
COPY --chmod=755 docker/backend/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN python -m compileall -q /app/src

USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --start-interval=2s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/system/health', timeout=4)"]

ENTRYPOINT ["entrypoint.sh"]
# Tek worker zorunlu: iş yürütücüsü ve hız sınırlayıcı süreç içinde durum tutar.
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
