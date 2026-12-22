FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    HOST=0.0.0.0

WORKDIR /app

# Install Python dependencies first for clean Docker layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source
COPY backend ./backend
COPY frontend ./frontend
COPY sample_uploads ./sample_uploads
COPY scripts ./scripts
COPY run.py README.md ./

# Ensure persistent data directories exist (mount persistent volume at /data in production)
RUN mkdir -p /data/uploads/archive /data/models /data/logs /data/backups /data/oulad /app/uploads

ENV EDULERT_DATA_DIR=/data \
    EDULERT_DB_PATH=/data/edulert.db

EXPOSE 8000

# Single worker REQUIRED for SQLite consistency.
# For multi-worker / concurrent institutional scale, migrate to PostgreSQL first.
# Pass --proxy-headers ONLY when EDULERT_TRUST_PROXY=true behind a trusted reverse proxy.
CMD ["sh", "-c", "PROXY_FLAG='--no-proxy-headers'; if [ \"$EDULERT_TRUST_PROXY\" = 'true' ]; then PROXY_FLAG='--proxy-headers'; fi; uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 $PROXY_FLAG"]
