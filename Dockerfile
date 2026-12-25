# Use Python 3.12 slim image
FROM python:3.12-slim

# Set working directory
WORKDIR /app

# Set PYTHONPATH so backend and src modules can be imported directly
ENV PYTHONPATH=/app:/app/backend \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

# Create dedicated non-root user
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser

# Install runtime dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code and release metadata
COPY --chown=appuser:appuser src/ src/
COPY --chown=appuser:appuser backend/ backend/
COPY --chown=appuser:appuser .release/ .release/
COPY --chown=appuser:appuser scripts/rollback.py scripts/sync_hustlehack_cards.py scripts/

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request, os; port = os.getenv('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health')" || exit 1

CMD ["sh", "-c", "exec uvicorn src.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
