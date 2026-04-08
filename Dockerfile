FROM python:3.10.13-slim-bullseye

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    wget \
    git \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements
COPY requirements-frozen.txt .

# Install Python dependencies
RUN pip install --upgrade pip setuptools wheel && \
    pip install -r requirements-frozen.txt

# Copy application
COPY . .

# Expose ports
EXPOSE 8000 3000 7880

# Default command
CMD ["uvicorn", "backend.app.token_server:app", "--host", "0.0.0.0", "--port", "8000"]
