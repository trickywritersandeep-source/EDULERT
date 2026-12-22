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

# Ensure upload & persistent data directories exist
RUN mkdir -p /app/uploads /data

EXPOSE 8000

# Single worker recommended for SQLite consistency
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
