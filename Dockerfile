FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    HOST=0.0.0.0 \
    EDULERT_DATA_DIR=/app \
    EDULERT_DB_PATH=/app/edulert.db

WORKDIR /app

# Install Python dependencies first for clean Docker layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source (includes bundled safe JSON OULAD models)
COPY backend ./backend
COPY frontend ./frontend
COPY models ./models
COPY sample_uploads ./sample_uploads
COPY scripts ./scripts
COPY run.py README.md ./

# Ensure writable runtime directories exist
RUN mkdir -p /app/uploads/archive /app/models /app/logs /app/backups /app/data/oulad /data

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT','8000') + '/api/health', timeout=3)"

# Runs uvicorn with --workers 1 (required for SQLite) and honors EDULERT_TRUST_PROXY cleanly
CMD ["python", "run.py"]
