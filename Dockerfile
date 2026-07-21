# =============================================================================
# WEDELIVERY PLATFORM - DOCKERFILE FOR KUBERNETES & OPENSHIFT
# =============================================================================
FROM python:3.12-slim

# Set working directory
WORKDIR /app

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DB_PATH=/app/data/delivery_platform.db \
    HOST=0.0.0.0 \
    PORT=8000

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    sqlite3 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
RUN pip install --no-cache-dir \
    fastapi==0.110.0 \
    uvicorn==0.28.0 \
    pydantic==2.6.4 \
    jinja2==3.1.3

# Copy application files
COPY database.py main.py ./
COPY static ./static
COPY templates ./templates

# Create database data volume folder and grant 777 permissions for OpenShift arbitrary UIDs
RUN mkdir -p /app/data && \
    chmod -R 777 /app && \
    chmod -R 777 /tmp

# Expose FastAPI application port
EXPOSE 8000

# Set Security Context for OpenShift SCC compliance
USER 1001

# Command to run application
CMD ["python", "main.py"]
