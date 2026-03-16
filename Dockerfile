# ---------------------------------------------------------------------------
# LeadForge — Multi-stage Docker build
#
# Stage 1: Install dependencies into a virtual environment
# Stage 2: Copy only the venv + source for a slim runtime image
#
# Target: Google Cloud Run (europe-west1)
# ---------------------------------------------------------------------------

# ---- Stage 1: builder -----------------------------------------------------
FROM python:3.11-slim AS builder

WORKDIR /app

# System deps for building asyncpg (requires libpq headers)
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc libpq-dev && \
    rm -rf /var/lib/apt/lists/*

# Create a virtual environment so we can copy it cleanly
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install Python dependencies
COPY pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir .

# Copy source code
COPY src/ ./src/
COPY alembic.ini ./
COPY alembic/ ./alembic/

# ---- Stage 2: runtime -----------------------------------------------------
FROM python:3.11-slim AS runtime

WORKDIR /app

# Runtime dependency: libpq for asyncpg
RUN apt-get update && \
    apt-get install -y --no-install-recommends libpq5 && \
    rm -rf /var/lib/apt/lists/*

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy application code
COPY --from=builder /app/src ./src
COPY --from=builder /app/alembic.ini ./
COPY --from=builder /app/alembic ./alembic

# Non-root user for security
RUN groupadd --gid 1001 leadforge && \
    useradd --uid 1001 --gid 1001 --no-create-home leadforge
USER leadforge

# Cloud Run uses PORT env var (default 8080)
ENV PORT=8080
EXPOSE ${PORT}

# Health check
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:${PORT}/health')" || exit 1

# Start uvicorn
CMD ["sh", "-c", "uvicorn leadforge.presentation.api.app:create_app --factory --host 0.0.0.0 --port ${PORT} --workers 2 --log-level info"]
